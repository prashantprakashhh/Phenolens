"""
Quantitative Phenotypic Profiling Engine.

Extracts per-cell morphological, fluorescence intensity, and spatial neighborhood
features using scikit-image `regionprops` and `scipy.spatial.cKDTree`, then assigns
an interpretable biological phenotype class.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree
from skimage.measure import regionprops

from app.schemas import CellFeature


def classify_phenotype(
    area_px: int,
    eccentricity: float,
    mean_dapi: float,
    mean_gfp: float,
    mean_tritc: float,
) -> str:
    if area_px < 230 and mean_tritc > 95.0:
        return "apoptotic"
    if eccentricity > 0.76 and mean_dapi > 120.0:
        return "mitotic"
    if area_px > 620:
        return "hypertrophic"
    if mean_tritc > 105.0:
        return "biomarker_high"
    return "normal"


def extract_cell_features(
    image_cyx: np.ndarray,
    instance_mask: np.ndarray,
    slide_id: str,
    model_name: str,
    pixel_size_um: float = 0.325,
) -> list[CellFeature]:
    """Compute morphological, multi-channel intensity, and spatial features for every segmented cell."""
    props = regionprops(instance_mask)
    if not props:
        return []

    centroids = np.array([[p.centroid[1], p.centroid[0]] for p in props], dtype=np.float32)
    if len(centroids) > 1:
        tree = cKDTree(centroids)
        dists, _ = tree.query(centroids, k=2)
        nn_dists = dists[:, 1]
    else:
        nn_dists = np.zeros(len(centroids), dtype=np.float32)

    dapi, gfp, tritc = image_cyx[0], image_cyx[1], image_cyx[2]
    px_area_um2 = pixel_size_um**2
    features: list[CellFeature] = []

    for idx, p in enumerate(props):
        coords = p.coords
        ys, xs = coords[:, 0], coords[:, 1]
        mean_dapi = float(dapi[ys, xs].mean())
        mean_gfp = float(gfp[ys, xs].mean())
        mean_tritc = float(tritc[ys, xs].mean())
        area_px = int(p.area)
        ecc = float(p.eccentricity)

        pheno = classify_phenotype(area_px, ecc, mean_dapi, mean_gfp, mean_tritc)
        features.append(
            CellFeature(
                cell_id=int(p.label),
                slide_id=slide_id,
                model_name=model_name,
                centroid_x=round(float(p.centroid[1]), 1),
                centroid_y=round(float(p.centroid[0]), 1),
                bbox=[int(v) for v in p.bbox],
                area_px=area_px,
                area_um2=round(area_px * px_area_um2, 2),
                perimeter_px=round(float(p.perimeter), 1),
                eccentricity=round(ecc, 3),
                solidity=round(float(p.solidity), 3),
                major_axis_length=round(float(p.axis_major_length), 1),
                mean_dapi=round(mean_dapi, 1),
                mean_gfp=round(mean_gfp, 1),
                mean_tritc=round(mean_tritc, 1),
                nn_distance_px=round(float(nn_dists[idx]), 1),
                phenotype_class=pheno,
            )
        )
    return features
