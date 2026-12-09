from pathlib import Path
import numpy as np

from app.imaging.generator import generate_microscopy_slide
from app.imaging.models import MODEL_REGISTRY
from app.imaging.features import extract_cell_features
from app.imaging.renderer import render_composite_png
from app.storage.ome_zarr import OMEZarrStore


def test_slide_generation_and_zarr_roundtrip(tmp_path: Path):
    img, gt_mask, genes = generate_microscopy_slide(size=256, compound="Paclitaxel 50nM", density="low", seed=7)
    assert img.shape == (3, 256, 256)
    assert img.dtype == np.uint8
    assert gt_mask.shape == (256, 256)
    assert gt_mask.max() >= 10
    assert "TP53" in genes

    store = OMEZarrStore(tmp_path)
    store.write_multiscale("TEST-001", img, gt_mask, levels=3)

    lvl0 = store.read_level("TEST-001", level=0)
    lvl1 = store.read_level("TEST-001", level=1)
    assert lvl0.shape == (3, 256, 256)
    assert lvl1.shape == (3, 128, 128)
    assert np.array_equal(lvl0, img)

    meta = store.get_metadata("TEST-001")
    assert meta["ome_ngff_version"] == "0.4"
    assert len(meta["datasets"]) == 3


def test_models_features_and_png_renderer():
    img, gt_mask, _ = generate_microscopy_slide(size=256, compound="Control DMSO", density="low", seed=9)
    for name, model in MODEL_REGISTRY.items():
        mask, ms = model.predict(img)
        assert mask.shape == (256, 256)
        assert ms >= 0.0
        feats = extract_cell_features(img, mask, slide_id="TEST-002", model_name=name)
        assert len(feats) > 0
        assert all(f.area_px > 0 for f in feats)

    png = render_composite_png(img, overlay_mask=gt_mask, overlay_key="gt")
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
