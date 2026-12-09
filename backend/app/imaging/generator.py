"""
Physically-inspired 3-channel fluorescence microscopy slide synthesizer.

Generates reproducible (3, H, W) uint8 stacks:
  - Ch 0 (DAPI): Nuclear chromatin texture + bright nucleoli
  - Ch 1 (GFP):  Cytoplasmic / F-actin envelope surrounding each nucleus
  - Ch 2 (TRITC): Functional biomarker (Ki-67 proliferation / Caspase-3 apoptosis)

Also emits exact pixel-accurate ground-truth instance segmentation masks (int32)
so downstream evaluation metrics (IoU, Dice, AJI, Panoptic Quality) are computed
against true cell instances.
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter


COMPOUND_PROFILES = {
    "Control DMSO": {
        "mitotic_prob": 0.08,
        "apoptotic_prob": 0.04,
        "hypertrophic_prob": 0.06,
        "biomarker_boost": 0.15,
        "gene_expression": {"TP53": 1.02, "MKI67": 1.45, "CASP3": 0.35, "VEGFA": 0.88},
    },
    "Paclitaxel 50nM": {
        "mitotic_prob": 0.34,
        "apoptotic_prob": 0.14,
        "hypertrophic_prob": 0.12,
        "biomarker_boost": 0.55,
        "gene_expression": {"TP53": 2.85, "MKI67": 3.40, "CASP3": 1.92, "VEGFA": 0.74},
    },
    "Bortezomib 20nM": {
        "mitotic_prob": 0.05,
        "apoptotic_prob": 0.42,
        "hypertrophic_prob": 0.05,
        "biomarker_boost": 0.72,
        "gene_expression": {"TP53": 4.10, "MKI67": 0.42, "CASP3": 4.85, "VEGFA": 0.61},
    },
    "RO-5126766 (RAF/MEK)": {
        "mitotic_prob": 0.06,
        "apoptotic_prob": 0.18,
        "hypertrophic_prob": 0.36,
        "biomarker_boost": 0.48,
        "gene_expression": {"TP53": 2.15, "MKI67": 0.68, "CASP3": 1.54, "VEGFA": 2.95},
    },
}


def generate_microscopy_slide(
    size: int = 512,
    compound: str = "Control DMSO",
    density: str = "medium",
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, dict[str, float]]:
    """Return (image_cyx uint8, gt_mask int32, gene_expression dict)."""
    rng = np.random.default_rng(seed)
    profile = COMPOUND_PROFILES.get(compound, COMPOUND_PROFILES["Control DMSO"])

    target_cells = {"low": 34, "medium": 56, "high": 82}.get(density, 56)

    dapi = np.zeros((size, size), dtype=np.float32)
    gfp = np.zeros((size, size), dtype=np.float32)
    tritc = np.zeros((size, size), dtype=np.float32)
    gt_mask = np.zeros((size, size), dtype=np.int32)

    yy, xx = np.ogrid[:size, :size]
    centers: list[tuple[float, float, float]] = []

    # Place cells with slight natural clustering while preventing heavy overlap
    attempts = 0
    cell_id = 1
    while len(centers) < target_cells and attempts < target_cells * 25:
        attempts += 1
        margin = 28
        if len(centers) > 4 and rng.random() < 0.25:
            # Occasional biological cluster near an existing cell
            px, py, pr = centers[rng.integers(0, len(centers))]
            angle = rng.uniform(0, 2 * np.pi)
            dist = pr * rng.uniform(2.15, 2.75)
            cy = float(np.clip(py + dist * np.sin(angle), margin, size - margin))
            cx = float(np.clip(px + dist * np.cos(angle), margin, size - margin))
        else:
            cy = float(rng.uniform(margin, size - margin))
            cx = float(rng.uniform(margin, size - margin))

        # Sample phenotype
        u = rng.random()
        if u < profile["apoptotic_prob"]:
            pheno = "apoptotic"
            rx = rng.uniform(6.5, 9.5)
            ry = rx * rng.uniform(0.75, 1.0)
        elif u < profile["apoptotic_prob"] + profile["mitotic_prob"]:
            pheno = "mitotic"
            rx = rng.uniform(11.0, 15.0)
            ry = rx * rng.uniform(0.45, 0.65)
        elif u < profile["apoptotic_prob"] + profile["mitotic_prob"] + profile["hypertrophic_prob"]:
            pheno = "hypertrophic"
            rx = rng.uniform(16.5, 21.5)
            ry = rx * rng.uniform(0.72, 0.95)
        else:
            pheno = "normal"
            rx = rng.uniform(10.5, 14.5)
            ry = rx * rng.uniform(0.68, 0.96)

        max_r = max(rx, ry)
        if any(np.hypot(cx - ox, cy - oy) < (max_r + orad) * 0.92 for ox, oy, orad in centers):
            continue

        theta = rng.uniform(0, np.pi)
        cos_t, sin_t = np.cos(theta), np.sin(theta)

        # Bounding slice for fast rendering
        pad = int(max_r * 2.2) + 4
        y0, y1 = max(0, int(cy) - pad), min(size, int(cy) + pad + 1)
        x0, x1 = max(0, int(cx) - pad), min(size, int(cx) + pad + 1)
        ly = yy[y0:y1, :] - cy
        lx = xx[:, x0:x1] - cx

        xr = lx * cos_t + ly * sin_t
        yr = -lx * sin_t + ly * cos_t

        # Subtle organic boundary perturbation
        ang = np.arctan2(yr, xr)
        wobble = 1.0 + 0.07 * np.sin(3 * ang + rng.uniform(0, 6.28)) + 0.04 * np.cos(5 * ang)
        nuc_dist = np.sqrt((xr / rx) ** 2 + (yr / ry) ** 2) / wobble
        cyto_dist = np.sqrt((xr / (rx * 1.55)) ** 2 + (yr / (ry * 1.55)) ** 2) / wobble

        nuc_region = nuc_dist <= 1.0
        cyto_region = cyto_dist <= 1.0

        # Nuclear DAPI profile with chromatin texture
        base_dapi = 215.0 if pheno == "mitotic" else (190.0 if pheno == "apoptotic" else 165.0)
        chromatin = 0.82 + 0.30 * rng.random(nuc_dist.shape)
        nuc_signal = np.where(
            nuc_region,
            base_dapi * np.clip(1.0 - 0.55 * (nuc_dist**2), 0.15, 1.0) * chromatin,
            0.0,
        )

        # Cytoplasmic GFP halo (stronger in normal/hypertrophic, weaker in apoptotic)
        gfp_scale = 55.0 if pheno == "apoptotic" else (155.0 if pheno == "hypertrophic" else 120.0)
        cyto_signal = np.where(
            cyto_region,
            gfp_scale * np.clip(1.0 - 0.72 * (cyto_dist**2), 0.1, 1.0),
            0.0,
        )

        # TRITC functional biomarker (elevated in apoptotic/mitotic or drug-responsive cells)
        tritc_active = (
            pheno in ("apoptotic", "mitotic")
            or rng.random() < profile["biomarker_boost"]
        )
        tritc_scale = rng.uniform(145.0, 225.0) if tritc_active else rng.uniform(12.0, 38.0)
        tritc_signal = np.where(
            nuc_dist <= 1.15,
            tritc_scale * np.clip(1.0 - 0.65 * (nuc_dist**2), 0.05, 1.0),
            0.0,
        )

        dapi[y0:y1, x0:x1] = np.maximum(dapi[y0:y1, x0:x1], nuc_signal)
        gfp[y0:y1, x0:x1] = np.maximum(gfp[y0:y1, x0:x1], cyto_signal)
        tritc[y0:y1, x0:x1] = np.maximum(tritc[y0:y1, x0:x1], tritc_signal)

        # Write non-overlapping instance IDs
        write_mask = nuc_region & (gt_mask[y0:y1, x0:x1] == 0)
        if int(write_mask.sum()) >= 25:
            gt_mask[y0:y1, x0:x1][write_mask] = cell_id
            centers.append((cx, cy, max_r))
            cell_id += 1

    # Simulate optical PSF + subtle background autofluorescence + sensor readout noise
    dapi = gaussian_filter(dapi, sigma=0.9) + rng.normal(7.0, 2.2, (size, size))
    gfp = gaussian_filter(gfp, sigma=1.35) + rng.normal(6.0, 2.0, (size, size))
    tritc = gaussian_filter(tritc, sigma=1.1) + rng.normal(5.0, 1.8, (size, size))

    image_cyx = np.stack(
        [
            np.clip(dapi, 0, 255).astype(np.uint8),
            np.clip(gfp, 0, 255).astype(np.uint8),
            np.clip(tritc, 0, 255).astype(np.uint8),
        ],
        axis=0,
    )

    # Perturb transcriptomic profile slightly per slide
    genes = {
        k: round(float(max(0.05, v * rng.uniform(0.92, 1.08))), 2)
        for k, v in profile["gene_expression"].items()
    }
    return image_cyx, gt_mask, genes
