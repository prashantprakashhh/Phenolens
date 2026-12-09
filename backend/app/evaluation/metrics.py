"""
Instance-level Bioimaging Segmentation Evaluation Engine.

Computes gold-standard biomedical segmentation metrics:
  - Precision, Recall, F1 @ IoU >= 0.50 (via Hungarian linear sum assignment)
  - Mean IoU & Dice across matched instances
  - Aggregated Jaccard Index (AJI) — standard digital pathology metric (Kumar et al.)
  - Panoptic Quality (PQ = SQ * RQ) — Kirillov et al. / HoVer-Net standard
  - Split Errors (1 GT cell broken into >=2 predicted masks)
  - Merge Errors (>=2 GT cells fused into 1 predicted mask)
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.schemas import DriftType, SegmentationMetrics


def evaluate_instance_segmentation(
    gt_mask: np.ndarray,
    pred_mask: np.ndarray,
    model_name: str,
    slide_id: str,
    inference_ms: float = 0.0,
    drift_type: DriftType = "none",
    drift_severity: float = 0.0,
    iou_threshold: float = 0.5,
) -> SegmentationMetrics:
    gt_ids = np.unique(gt_mask)
    gt_ids = gt_ids[gt_ids > 0]
    pred_ids = np.unique(pred_mask)
    pred_ids = pred_ids[pred_ids > 0]

    n_gt = len(gt_ids)
    n_pred = len(pred_ids)

    if n_gt == 0 and n_pred == 0:
        return SegmentationMetrics(
            model_name=model_name,
            slide_id=slide_id,
            drift_type=drift_type,
            drift_severity=drift_severity,
            gt_count=0,
            pred_count=0,
            true_positives=0,
            false_positives=0,
            false_negatives=0,
            split_errors=0,
            merge_errors=0,
            precision=1.0,
            recall=1.0,
            f1_score=1.0,
            mean_iou=1.0,
            dice_score=1.0,
            aji=1.0,
            segmentation_quality=1.0,
            recognition_quality=1.0,
            panoptic_quality=1.0,
            inference_ms=inference_ms,
        )

    if n_gt == 0 or n_pred == 0:
        return SegmentationMetrics(
            model_name=model_name,
            slide_id=slide_id,
            drift_type=drift_type,
            drift_severity=drift_severity,
            gt_count=n_gt,
            pred_count=n_pred,
            true_positives=0,
            false_positives=n_pred,
            false_negatives=n_gt,
            split_errors=0,
            merge_errors=0,
            precision=0.0,
            recall=0.0,
            f1_score=0.0,
            mean_iou=0.0,
            dice_score=0.0,
            aji=0.0,
            segmentation_quality=0.0,
            recognition_quality=0.0,
            panoptic_quality=0.0,
            inference_ms=inference_ms,
        )

    # Remap labels to contiguous 1..N indices for fast O(H*W) pairwise overlap counting
    gt_remap = np.zeros(int(gt_ids.max()) + 1, dtype=np.int32)
    gt_remap[gt_ids] = np.arange(1, n_gt + 1, dtype=np.int32)
    pred_remap = np.zeros(int(pred_ids.max()) + 1, dtype=np.int32)
    pred_remap[pred_ids] = np.arange(1, n_pred + 1, dtype=np.int32)

    g = gt_remap[gt_mask]
    p = pred_remap[pred_mask]

    gt_areas = np.bincount(g.ravel(), minlength=n_gt + 1)[1:].astype(np.float64)
    pred_areas = np.bincount(p.ravel(), minlength=n_pred + 1)[1:].astype(np.float64)

    # Joint histogram via flat pair index
    both = (g > 0) & (p > 0)
    pair_idx = g[both].astype(np.int64) * (n_pred + 1) + p[both].astype(np.int64)
    counts = np.bincount(pair_idx, minlength=(n_gt + 1) * (n_pred + 1))
    inter = counts.reshape((n_gt + 1, n_pred + 1))[1:, 1:].astype(np.float64)

    union = gt_areas[:, None] + pred_areas[None, :] - inter
    iou_matrix = np.divide(inter, union, out=np.zeros_like(inter), where=union > 0)

    # Optimal one-to-one matching via Hungarian algorithm
    row_ind, col_ind = linear_sum_assignment(-iou_matrix)
    matched_ious: list[float] = []
    matched_dices: list[float] = []

    for r, c in zip(row_ind, col_ind):
        iou_val = float(iou_matrix[r, c])
        if iou_val >= iou_threshold:
            matched_ious.append(iou_val)
            denom = gt_areas[r] + pred_areas[c]
            matched_dices.append(float(2.0 * inter[r, c] / denom) if denom > 0 else 0.0)

    tp = len(matched_ious)
    fp = n_pred - tp
    fn = n_gt - tp

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    sq = float(np.mean(matched_ious)) if matched_ious else 0.0
    rq = tp / (tp + 0.5 * fp + 0.5 * fn) if (tp + 0.5 * fp + 0.5 * fn) > 0 else 0.0
    pq = sq * rq
    mean_dice = float(np.mean(matched_dices)) if matched_dices else 0.0

    # Aggregated Jaccard Index (AJI)
    used_pred = np.zeros(n_pred, dtype=bool)
    overall_inter = 0.0
    overall_union = 0.0
    for i in range(n_gt):
        best_j = int(np.argmax(iou_matrix[i]))
        if iou_matrix[i, best_j] > 0:
            overall_inter += inter[i, best_j]
            overall_union += union[i, best_j]
            used_pred[best_j] = True
        else:
            overall_union += gt_areas[i]
    overall_union += float(pred_areas[~used_pred].sum())
    aji = overall_inter / overall_union if overall_union > 0 else 0.0

    # Split errors: a GT cell has >=2 predicted cells overlapping >=20% of their own area
    pred_overlap_frac = np.divide(inter, pred_areas[None, :], out=np.zeros_like(inter), where=pred_areas[None, :] > 0)
    split_errors = int(np.sum(np.sum(pred_overlap_frac >= 0.25, axis=1) >= 2))

    # Merge errors: a predicted cell overlaps >=2 GT cells each by >=25% of the GT cell's area
    gt_overlap_frac = np.divide(inter, gt_areas[:, None], out=np.zeros_like(inter), where=gt_areas[:, None] > 0)
    merge_errors = int(np.sum(np.sum(gt_overlap_frac >= 0.25, axis=0) >= 2))

    return SegmentationMetrics(
        model_name=model_name,
        slide_id=slide_id,
        drift_type=drift_type,
        drift_severity=round(float(drift_severity), 2),
        gt_count=n_gt,
        pred_count=n_pred,
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        split_errors=split_errors,
        merge_errors=merge_errors,
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1_score=round(f1, 4),
        mean_iou=round(sq, 4),
        dice_score=round(mean_dice, 4),
        aji=round(float(aji), 4),
        segmentation_quality=round(sq, 4),
        recognition_quality=round(rq, 4),
        panoptic_quality=round(pq, 4),
        inference_ms=round(float(inference_ms), 2),
    )
