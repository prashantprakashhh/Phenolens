"""
Multimodal Phenotype & Cohort Semantic Query Engine.

Uses Gemini (when GEMINI_API_KEY is configured) to translate free-form
scientific questions into structured imaging + transcriptomic filter plans,
with a zero-key deterministic fallback for offline/CI execution.
"""

from __future__ import annotations

import json
import os
import re
import httpx

from app.schemas import CellFeature, SemanticQueryResponse, SlideSummary


PHENOTYPE_KEYWORDS = {
    "mitotic": ["mitotic", "mitosis", "dividing", "elongated"],
    "apoptotic": ["apoptotic", "apoptosis", "shrunken", "dying", "caspase"],
    "hypertrophic": ["hypertrophic", "enlarged", "large", "giant", "swollen"],
    "biomarker_high": ["biomarker", "tritc", "ki-67", "ki67", "high intensity", "positive"],
    "normal": ["normal", "healthy", "baseline"],
}

COMPOUND_KEYWORDS = {
    "Paclitaxel": ["paclitaxel", "taxol"],
    "Bortezomib": ["bortezomib", "velcade"],
    "RO-5126766": ["ro-5126766", "raf", "mek", "roche"],
    "Control DMSO": ["control", "dmso", "untreated", "vehicle"],
}

CELL_LINES = ["HeLa", "A549", "U2OS"]
GENES = ["TP53", "MKI67", "CASP3", "VEGFA"]


def _llm_parse_filters(query: str) -> dict | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    prompt = (
        "Extract structured bioimaging cohort filters from this query as strict JSON with keys: "
        '{"compounds": [], "cell_lines": [], "phenotypes": [], "min_area_px": null, '
        '"min_tritc": null, "crowded": false, "genes_gt": {}}. '
        "Valid compounds: Paclitaxel, Bortezomib, RO-5126766, Control DMSO. "
        "Valid cell_lines: HeLa, A549, U2OS. "
        "Valid phenotypes: normal, mitotic, apoptotic, hypertrophic, biomarker_high. "
        f"Query: {query}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    try:
        resp = httpx.post(
            url,
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
            },
            timeout=6.0,
        )
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)
    except Exception:
        return None


def execute_multimodal_query(
    query: str,
    slides: list[SlideSummary],
    cells_by_slide: dict[str, list[CellFeature]],
) -> SemanticQueryResponse:
    q = query.strip()
    ql = q.lower()
    plan: list[str] = []
    matched_slides = list(slides)

    llm_filters = _llm_parse_filters(q)
    if llm_filters:
        plan.append("LLM_PLANNER(gemini-2.5-flash -> structured_filters)")
        matched_compounds = llm_filters.get("compounds") or []
        matched_lines = llm_filters.get("cell_lines") or []
        matched_phenos = llm_filters.get("phenotypes") or []
        genes_gt = llm_filters.get("genes_gt") or {}
        min_area = llm_filters.get("min_area_px")
        min_tritc = llm_filters.get("min_tritc")
        crowded = bool(llm_filters.get("crowded"))
    else:
        matched_compounds = [c for c, kws in COMPOUND_KEYWORDS.items() if any(kw in ql for kw in kws)]
        matched_lines = [cl for cl in CELL_LINES if cl.lower() in ql]
        matched_phenos = [p for p, kws in PHENOTYPE_KEYWORDS.items() if any(kw in ql for kw in kws)]
        genes_gt = {}
        for gene in GENES:
            if gene.lower() in ql:
                m = re.search(rf"{gene.lower()}\s*(?:>|>=)\s*([0-9]+(?:\.[0-9]+)?)", ql)
                if m:
                    genes_gt[gene] = float(m.group(1))
                elif any(w in ql for w in ("high", "elevated", "upregulated")):
                    genes_gt[gene] = 2.0
        area_m = re.search(r"area\s*(?:>|above|over)\s*(\d+)", ql)
        min_area = int(area_m.group(1)) if area_m else None
        tritc_m = re.search(r"(?:tritc|biomarker)\s*(?:>|above|over)\s*(\d+)", ql)
        min_tritc = float(tritc_m.group(1)) if tritc_m else None
        crowded = any(w in ql for w in ("cluster", "dense", "crowded"))

    if matched_compounds:
        matched_slides = [
            s for s in matched_slides
            if any(c.lower() in s.cohort.compound.lower() for c in matched_compounds)
        ]
        plan.append(f"FILTER_COHORT(compound IN {matched_compounds})")

    if matched_lines:
        matched_slides = [s for s in matched_slides if s.cohort.cell_line in matched_lines]
        plan.append(f"FILTER_COHORT(cell_line IN {matched_lines})")

    for gene, val in genes_gt.items():
        matched_slides = [s for s in matched_slides if s.cohort.gene_expression.get(gene, 0) >= val]
        plan.append(f"FILTER_TRANSCRIPTOMICS({gene} >= {val} log2FC)")

    slide_ids = {s.slide_id for s in matched_slides}
    matched_cells: list[CellFeature] = []
    for sid in slide_ids:
        matched_cells.extend(cells_by_slide.get(sid, []))

    if matched_phenos:
        matched_cells = [c for c in matched_cells if c.phenotype_class in matched_phenos]
        plan.append(f"FILTER_PHENOTYPE(class IN {matched_phenos})")

    if min_area is not None:
        matched_cells = [c for c in matched_cells if c.area_px > min_area]
        plan.append(f"FILTER_MORPHOLOGY(area_px > {min_area})")

    if min_tritc is not None:
        matched_cells = [c for c in matched_cells if c.mean_tritc > min_tritc]
        plan.append(f"FILTER_FLUORESCENCE(mean_tritc > {min_tritc})")

    if crowded:
        matched_cells = [c for c in matched_cells if c.nn_distance_px < 34.0]
        plan.append("FILTER_SPATIAL(nn_distance_px < 34.0 px)")

    if "abnormal" in ql and not matched_phenos:
        matched_cells = [c for c in matched_cells if c.phenotype_class != "normal"]
        plan.append("FILTER_PHENOTYPE(class != 'normal')")

    if not plan:
        plan.append("SCAN_ALL_COHORTS(limit=120)")

    matched_cells.sort(key=lambda c: (c.mean_tritc, c.area_px), reverse=True)
    total_count = len(matched_cells)

    if any(p.startswith(("FILTER_PHENOTYPE", "FILTER_MORPHOLOGY", "FILTER_SPATIAL")) for p in plan):
        active_slide_ids = {c.slide_id for c in matched_cells}
        matched_slides = [s for s in matched_slides if s.slide_id in active_slide_ids]

    intent = "LLM_MULTIMODAL_RETRIEVAL" if llm_filters else "DETERMINISTIC_MULTIMODAL_RETRIEVAL"

    if total_count == 0:
        summary = "No cells matched all combined imaging and cohort constraints."
    else:
        avg_area = sum(c.area_um2 for c in matched_cells) / total_count
        avg_tritc = sum(c.mean_tritc for c in matched_cells) / total_count
        summary = (
            f"Matched {total_count} cells across {len(matched_slides)} slide(s). "
            f"Mean nuclear area: {avg_area:.1f} um^2 | Mean TRITC intensity: {avg_tritc:.1f} AU."
        )

    return SemanticQueryResponse(
        query=q,
        parsed_intent=intent,
        executed_plan=plan,
        matched_slides=matched_slides,
        matched_cells=matched_cells[:120],
        summary=summary,
        total_matched_cells=total_count,
    )