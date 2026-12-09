import numpy as np

from app.evaluation.metrics import evaluate_instance_segmentation
from app.imaging.drift import apply_drift
from app.imaging.generator import generate_microscopy_slide


def test_perfect_match_metrics():
    _, gt_mask, _ = generate_microscopy_slide(size=256, density="low", seed=11)
    m = evaluate_instance_segmentation(gt_mask, gt_mask.copy(), "cellpose_cyto3", "SLD-T")
    assert m.panoptic_quality == 1.0
    assert m.aji == 1.0
    assert m.dice_score == 1.0
    assert m.split_errors == 0
    assert m.merge_errors == 0


def test_all_drift_perturbations_preserve_shape_and_dtype():
    img, _, _ = generate_microscopy_slide(size=256, density="low", seed=12)
    for drift_type in [
        "defocus_blur",
        "illumination_vignette",
        "shot_noise",
        "channel_shift",
        "stain_attenuation",
    ]:
        out = apply_drift(img, drift_type, severity=0.6)
        assert out.shape == img.shape
        assert out.dtype == np.uint8
        assert not np.array_equal(out, img)
