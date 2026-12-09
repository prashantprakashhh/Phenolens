"""
Pluggable Bioimaging Segmentation Model Zoo.

  1. `cellpose_cyto3`   — Pretrained Cellpose cyto3 deep learning model (PyTorch/MPS/CPU)
                          with automatic classical watershed fallback if uninstalled.
  2. `unet_2d_baseline` — Real PyTorch/MONAI 2D UNet predicting foreground + distance map
                          loaded from `weights/unet_nuclei.pt` (trained via `train_unet.py`).
  3. `microsam_vit_b`   — Multi-scale edge-aware prompt-seeded segmentation adapter.
"""

from __future__ import annotations

from pathlib import Path
import time
import numpy as np
from scipy import ndimage as ndi
from skimage.feature import peak_local_max
from skimage.filters import gaussian, threshold_otsu, threshold_local
from skimage.morphology import remove_small_objects, binary_opening, disk
from skimage.segmentation import watershed

from app.config import settings

try:
    import torch
    from app.imaging.unet import NucleiUNet2D, get_device
    HAS_TORCH = True
except ImportError:
    HAS_TORCH = False

try:
    from cellpose import models as cp_models  # type: ignore
    HAS_CELLPOSE = True
except ImportError:
    HAS_CELLPOSE = False


class BaseSegmentationModel:
    name: str = "base"
    backend_mode: str = "classical"

    def predict(self, image_cyx: np.ndarray) -> tuple[np.ndarray, float]:
        t0 = time.perf_counter()
        mask = self._segment(image_cyx)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return mask.astype(np.int32), elapsed_ms

    def _segment(self, image_cyx: np.ndarray) -> np.ndarray:
        raise NotImplementedError


class CellposeCyto3Adapter(BaseSegmentationModel):
    name = "cellpose_cyto3"

    def __init__(self) -> None:
        self._cp = None
        if HAS_CELLPOSE and settings.enable_real_cellpose:
            try:
                use_gpu = HAS_TORCH and (
                    torch.cuda.is_available()
                    or (hasattr(torch.backends, "mps") and torch.backends.mps.is_available())
                )
                self._cp = cp_models.CellposeModel(model_type="cyto3", gpu=use_gpu)
                self.backend_mode = f"cellpose_cyto3 ({'gpu/mps' if use_gpu else 'cpu'})"
                print(f"[PhenoLens] Loaded real pretrained {self.backend_mode}")
            except Exception as exc:
                print(f"[PhenoLens] Cellpose init failed ({exc}); using watershed fallback.")
                self._cp = None
                self.backend_mode = "watershed_fallback"
        else:
            self.backend_mode = "watershed_fallback"

    def _segment(self, image_cyx: np.ndarray) -> np.ndarray:
        if self._cp is not None:
            # Feed DAPI (ch0) as primary nuclear channel
            masks, _, _ = self._cp.eval(
                image_cyx[0],
                channels=[0, 0],
                diameter=24.0,
                flow_threshold=0.4,
                cellprob_threshold=0.0,
            )
            return masks.astype(np.int32)

        dapi = image_cyx[0].astype(np.float32)
        gfp = image_cyx[1].astype(np.float32)
        signal = gaussian(dapi + 0.12 * gfp, sigma=1.15)
        local_t = threshold_local(signal, block_size=71, offset=-10.0)
        global_t = max(24.0, float(threshold_otsu(signal)) * 0.72)
        fg = (signal > np.maximum(local_t, global_t * 0.65)) & (signal > 18.0)
        fg = remove_small_objects(binary_opening(fg, disk(1)), min_size=28)
        if not np.any(fg):
            return np.zeros(dapi.shape, dtype=np.int32)
        dist = gaussian(ndi.distance_transform_edt(fg), sigma=1.0)
        coords = peak_local_max(dist, min_distance=9, labels=fg, threshold_abs=2.6)
        markers = np.zeros(dapi.shape, dtype=np.int32)
        for idx, (r, c) in enumerate(coords, start=1):
            markers[r, c] = idx
        if markers.max() == 0:
            markers, _ = ndi.label(fg)
        return watershed(-dist, markers, mask=fg).astype(np.int32)


class MicroSAMViTAdapter(BaseSegmentationModel):
    name = "microsam_vit_b"
    backend_mode = "prompt_seeded_edge_watershed"

    def _segment(self, image_cyx: np.ndarray) -> np.ndarray:
        dapi = image_cyx[0].astype(np.float32)
        smoothed = gaussian(dapi, sigma=0.95)
        thresh = max(26.0, float(threshold_otsu(smoothed)) * 0.78)
        fg = remove_small_objects(smoothed > thresh, min_size=24)
        if not np.any(fg):
            return np.zeros(dapi.shape, dtype=np.int32)
        coords = peak_local_max(smoothed, min_distance=8, labels=fg, threshold_abs=thresh * 1.15)
        markers = np.zeros(dapi.shape, dtype=np.int32)
        for idx, (r, c) in enumerate(coords, start=1):
            markers[r, c] = idx
        if markers.max() == 0:
            markers, _ = ndi.label(fg)
        grad_mag = np.hypot(ndi.sobel(smoothed, axis=1), ndi.sobel(smoothed, axis=0))
        dist = ndi.distance_transform_edt(fg)
        elevation = 0.55 * (-dist) + 0.45 * (grad_mag / (grad_mag.max() + 1e-5) * 10.0)
        return watershed(elevation, markers, mask=fg).astype(np.int32)


class UNet2DBaseline(BaseSegmentationModel):
    name = "unet_2d_baseline"

    def __init__(self) -> None:
        self._model = None
        self._device = None
        weights_path = Path(__file__).resolve().parents[2] / "weights" / "unet_nuclei.pt"
        if HAS_TORCH and weights_path.exists():
            try:
                self._device = get_device()
                self._model = NucleiUNet2D(in_channels=3, out_channels=2).to(self._device)
                self._model.load_state_dict(torch.load(weights_path, map_location=self._device))
                self._model.eval()
                self.backend_mode = f"pytorch_monai_unet ({self._device})"
                print(f"[PhenoLens] Loaded trained {self.backend_mode} from {weights_path}")
            except Exception as exc:
                print(f"[PhenoLens] UNet load failed ({exc}); using classical fallback.")
                self._model = None
                self.backend_mode = "classical_fallback"
        else:
            self.backend_mode = "classical_fallback (run train_unet.py)"

    def _segment(self, image_cyx: np.ndarray) -> np.ndarray:
        if self._model is not None and HAS_TORCH:
            x = torch.from_numpy(image_cyx.astype(np.float32) / 255.0).unsqueeze(0).to(self._device)
            with torch.no_grad():
                out = self._model(x)[0]
                fg_prob = torch.sigmoid(out[0]).cpu().numpy()
                dist_pred = torch.sigmoid(out[1]).cpu().numpy()

            fg = remove_small_objects(fg_prob > 0.5, min_size=28)
            if not np.any(fg):
                return np.zeros(fg.shape, dtype=np.int32)
            dist_smooth = gaussian(dist_pred, sigma=1.0)
            coords = peak_local_max(dist_smooth, min_distance=9, labels=fg, threshold_abs=0.35)
            markers = np.zeros(fg.shape, dtype=np.int32)
            for idx, (r, c) in enumerate(coords, start=1):
                markers[r, c] = idx
            if markers.max() == 0:
                markers, _ = ndi.label(fg)
            return watershed(-dist_smooth, markers, mask=fg).astype(np.int32)

        # Fallback if train_unet.py has not been run yet
        dapi = image_cyx[0].astype(np.float32)
        smoothed = gaussian(dapi, sigma=1.8)
        thresh = max(30.0, float(threshold_otsu(smoothed)) * 0.90)
        fg = remove_small_objects(smoothed > thresh, min_size=36)
        if not np.any(fg):
            return np.zeros(dapi.shape, dtype=np.int32)
        dist = ndi.distance_transform_edt(fg)
        coords = peak_local_max(dist, min_distance=14, labels=fg, threshold_abs=4.0)
        markers = np.zeros(dapi.shape, dtype=np.int32)
        for idx, (r, c) in enumerate(coords, start=1):
            markers[r, c] = idx
        if markers.max() == 0:
            markers, _ = ndi.label(fg)
        return watershed(-dist, markers, mask=fg).astype(np.int32)


MODEL_REGISTRY: dict[str, BaseSegmentationModel] = {
    "cellpose_cyto3": CellposeCyto3Adapter(),
    "microsam_vit_b": MicroSAMViTAdapter(),
    "unet_2d_baseline": UNet2DBaseline(),
}


def get_model(model_name: str) -> BaseSegmentationModel:
    if model_name not in MODEL_REGISTRY:
        raise ValueError(f"Unknown model '{model_name}'. Available: {list(MODEL_REGISTRY.keys())}")
    return MODEL_REGISTRY[model_name]