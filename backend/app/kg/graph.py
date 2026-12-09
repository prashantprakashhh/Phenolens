"""
PhenoLens Bioimaging Knowledge Graph (RDF/OWL + SPARQL 1.1).

Materializes OME-Zarr slides, compound treatments, biological pathways,
transcriptomic profiles, CV model runs, evaluation metrics, and top cell
phenotypes into a typed RDF graph.
"""

from __future__ import annotations

import threading
from typing import Any
from rdflib import Graph, Literal, Namespace, RDF, RDFS, XSD

PHENO = Namespace("https://phenolens.bio/ontology#")
PROV = Namespace("http://www.w3.org/ns/prov#")

COMPOUND_PATHWAYS = {
    "Control DMSO": "Baseline_Homeostasis",
    "Paclitaxel 50nM": "Microtubule_Mitotic_Arrest",
    "Bortezomib 20nM": "Proteasome_Apoptosis",
    "RO-5126766 (RAF/MEK)": "RAS_RAF_MEK_MAPK_Signaling",
}

PRESET_SPARQL = [
    {
        "title": "Slides & Pathways with Upregulated Apoptosis (CASP3 >= 2.0)",
        "query": """PREFIX pheno: <https://phenolens.bio/ontology#>
SELECT ?slideId ?compound ?pathway ?casp3 WHERE {
  ?slide a pheno:Slide ;
         pheno:slideId ?slideId ;
         pheno:treatedWith ?comp ;
         pheno:hasTranscriptome ?tx .
  ?comp rdfs:label ?compound ;
        pheno:targetsPathway ?pw .
  ?pw rdfs:label ?pathway .
  ?tx pheno:geneSymbol "CASP3" ;
      pheno:log2FC ?casp3 .
  FILTER(?casp3 >= 2.0)
} ORDER BY DESC(?casp3)""",
    },
    {
        "title": "Model Leaderboard Ranked by Panoptic Quality (PQ)",
        "query": """PREFIX pheno: <https://phenolens.bio/ontology#>
SELECT ?slideId ?model ?pq ?aji ?merges ?qcStatus WHERE {
  ?run a pheno:SegmentationRun ;
       pheno:onSlide ?slide ;
       pheno:usedModel ?model ;
       pheno:panopticQuality ?pq ;
       pheno:aji ?aji ;
       pheno:mergeErrors ?merges ;
       pheno:qcStatus ?qcStatus .
  ?slide pheno:slideId ?slideId .
} ORDER BY DESC(?pq) LIMIT 12""",
    },
    {
        "title": "Cross-Modal: Abnormal Phenotypes Linked to Compound Pathways",
        "query": """PREFIX pheno: <https://phenolens.bio/ontology#>
SELECT ?slideId ?compound ?pathway ?phenotype (COUNT(?cell) AS ?cellCount) WHERE {
  ?slide pheno:slideId ?slideId ;
         pheno:treatedWith ?comp .
  ?comp rdfs:label ?compound ;
        pheno:targetsPathway ?pw .
  ?pw rdfs:label ?pathway .
  ?cell a pheno:CellInstance ;
        pheno:belongsToSlide ?slide ;
        pheno:phenotypeClass ?phenotype .
  FILTER(?phenotype != "normal")
} GROUP BY ?slideId ?compound ?pathway ?phenotype ORDER BY DESC(?cellCount)""",
    },
]


class PhenoKnowledgeGraph:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.g = Graph()
        self.g.bind("pheno", PHENO)
        self.g.bind("prov", PROV)
        self._init_tbox()

    def _init_tbox(self) -> None:
        classes = [
            "Slide", "Compound", "CellLine", "Pathway",
            "TranscriptomeEntry", "VisionModel", "SegmentationRun", "CellInstance",
        ]
        for cls in classes:
            self.g.add((PHENO[cls], RDF.type, RDFS.Class))
            self.g.add((PHENO[cls], RDFS.label, Literal(cls)))

    def sync_from_repository(self, repo: Any) -> None:
        """Rebuild the ABox triples from the active PhenoLens repository."""
        with self._lock:
            self.g = Graph()
            self.g.bind("pheno", PHENO)
            self.g.bind("prov", PROV)
            self._init_tbox()

            for slide_id, slide in repo.slides.items():
                s_uri = PHENO[f"slide/{slide_id}"]
                comp_slug = slide.cohort.compound.replace(" ", "_").replace("/", "_")
                comp_uri = PHENO[f"compound/{comp_slug}"]
                pw_name = COMPOUND_PATHWAYS.get(slide.cohort.compound, "Cellular_Stress_Response")
                pw_uri = PHENO[f"pathway/{pw_name}"]
                line_uri = PHENO[f"cellline/{slide.cohort.cell_line}"]

                self.g.add((s_uri, RDF.type, PHENO.Slide))
                self.g.add((s_uri, PHENO.slideId, Literal(slide_id)))
                self.g.add((s_uri, RDFS.label, Literal(slide.name)))
                self.g.add((s_uri, PHENO.plateWell, Literal(slide.cohort.plate_well)))
                self.g.add((s_uri, PHENO.pixelSizeUm, Literal(slide.cohort.pixel_size_um, datatype=XSD.float)))
                self.g.add((s_uri, PHENO.treatedWith, comp_uri))
                self.g.add((s_uri, PHENO.hasCellLine, line_uri))

                self.g.add((comp_uri, RDF.type, PHENO.Compound))
                self.g.add((comp_uri, RDFS.label, Literal(slide.cohort.compound)))
                self.g.add((comp_uri, PHENO.targetsPathway, pw_uri))

                self.g.add((pw_uri, RDF.type, PHENO.Pathway))
                self.g.add((pw_uri, RDFS.label, Literal(pw_name.replace("_", " "))))

                self.g.add((line_uri, RDF.type, PHENO.CellLine))
                self.g.add((line_uri, RDFS.label, Literal(slide.cohort.cell_line)))

                for gene, fc in slide.cohort.gene_expression.items():
                    tx_uri = PHENO[f"tx/{slide_id}/{gene}"]
                    self.g.add((tx_uri, RDF.type, PHENO.TranscriptomeEntry))
                    self.g.add((tx_uri, PHENO.geneSymbol, Literal(gene)))
                    self.g.add((tx_uri, PHENO.log2FC, Literal(float(fc), datatype=XSD.float)))
                    self.g.add((s_uri, PHENO.hasTranscriptome, tx_uri))

                # Segmentation runs & QC gate status
                for (sid, mname), metric in repo.metrics.items():
                    if sid != slide_id:
                        continue
                    run_uri = PHENO[f"run/{slide_id}/{mname}"]
                    qc = "PASS" if (metric.panoptic_quality >= 0.85 and metric.merge_errors <= 3) else "WARN"
                    self.g.add((run_uri, RDF.type, PHENO.SegmentationRun))
                    self.g.add((run_uri, PHENO.onSlide, s_uri))
                    self.g.add((run_uri, PHENO.usedModel, Literal(mname)))
                    self.g.add((run_uri, PHENO.panopticQuality, Literal(metric.panoptic_quality, datatype=XSD.float)))
                    self.g.add((run_uri, PHENO.aji, Literal(metric.aji, datatype=XSD.float)))
                    self.g.add((run_uri, PHENO.mergeErrors, Literal(metric.merge_errors, datatype=XSD.integer)))
                    self.g.add((run_uri, PHENO.qcStatus, Literal(qc)))

                # Index detected cells from primary model (cellpose_cyto3)
                for cell in repo.features.get((slide_id, "cellpose_cyto3"), []):
                    c_uri = PHENO[f"cell/{slide_id}/{cell.cell_id}"]
                    self.g.add((c_uri, RDF.type, PHENO.CellInstance))
                    self.g.add((c_uri, PHENO.belongsToSlide, s_uri))
                    self.g.add((c_uri, PHENO.phenotypeClass, Literal(cell.phenotype_class)))
                    self.g.add((c_uri, PHENO.areaUm2, Literal(cell.area_um2, datatype=XSD.float)))
                    self.g.add((c_uri, PHENO.meanTritc, Literal(cell.mean_tritc, datatype=XSD.float)))

    def run_sparql(self, query: str) -> dict[str, Any]:
        with self._lock:
            qres = self.g.query(query)
            columns = [str(v) for v in qres.vars] if qres.vars else []
            rows = [
                {col: str(row[i]) if row[i] is not None else "" for i, col in enumerate(columns)}
                for row in qres
            ]
            return {"columns": columns, "rows": rows, "row_count": len(rows)}

    def summary(self) -> dict[str, Any]:
        with self._lock:
            return {
                "triple_count": len(self.g),
                "namespaces": {"pheno": str(PHENO), "prov": str(PROV)},
                "presets": PRESET_SPARQL,
            }

    def export_turtle(self) -> str:
        with self._lock:
            return self.g.serialize(format="turtle")


kg = PhenoKnowledgeGraph()