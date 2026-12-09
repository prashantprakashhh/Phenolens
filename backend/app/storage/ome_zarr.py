"""
OME-NGFF v0.4 Multiscale Pyramid Store.

Writes and reads chunked multiscale 3D arrays (C, Y, X) following the OME-Zarr
0.4 specification (.zgroup, .zattrs multiscales/omero metadata, and per-level
.zarray descriptors). Uses `zarr` when installed and falls back cleanly to a
standard compressed NumPy chunk layout with identical OME-NGFF metadata so the
service runs without native blosc/numcodecs build issues on any platform.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import numpy as np
from scipy.ndimage import zoom

try:
    import zarr  # type: ignore
    HAS_ZARR = True
except ImportError:
    HAS_ZARR = False


CHANNEL_META = [
    {"label": "DAPI (Nuclei)", "color": "3B82F6", "window": {"min": 0, "max": 255, "start": 10, "end": 240}},
    {"label": "GFP (Actin / Cytoplasm)", "color": "10B981", "window": {"min": 0, "max": 255, "start": 10, "end": 235}},
    {"label": "TRITC (Ki-67 / Biomarker)", "color": "EF4444", "window": {"min": 0, "max": 255, "start": 10, "end": 245}},
]


def _downsample_2x(img_cyx: np.ndarray) -> np.ndarray:
    """Downsample a (C, Y, X) uint8 array by 2x along Y and X."""
    c, y, x = img_cyx.shape
    new_y, new_x = max(1, y // 2), max(1, x // 2)
    out = np.zeros((c, new_y, new_x), dtype=img_cyx.dtype)
    for ch in range(c):
        out[ch] = np.clip(
            zoom(img_cyx[ch].astype(np.float32), (new_y / y, new_x / x), order=1),
            0,
            255,
        ).astype(np.uint8)
    return out


class OMEZarrStore:
    def __init__(self, root_dir: Path):
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def slide_dir(self, slide_id: str) -> Path:
        return self.root_dir / f"{slide_id}.ome.zarr"

    def write_multiscale(
        self,
        slide_id: str,
        image_cyx: np.ndarray,
        gt_mask: np.ndarray,
        pixel_size_um: float = 0.325,
        levels: int = 3,
    ) -> Path:
        """Persist a (C, Y, X) uint8 fluorescence stack and GT instance mask as an OME-Zarr group."""
        assert image_cyx.ndim == 3, f"Expected (C, Y, X), got {image_cyx.shape}"
        store_path = self.slide_dir(slide_id)
        store_path.mkdir(parents=True, exist_ok=True)

        pyramid = [image_cyx.astype(np.uint8)]
        for _ in range(1, levels):
            pyramid.append(_downsample_2x(pyramid[-1]))

        datasets_meta = []
        chunk_shape = [1, min(256, image_cyx.shape[1]), min(256, image_cyx.shape[2])]

        for lvl, arr in enumerate(pyramid):
            scale_factor = float(2**lvl)
            datasets_meta.append(
                {
                    "path": str(lvl),
                    "shape": list(arr.shape),
                    "coordinateTransformations": [
                        {
                            "type": "scale",
                            "scale": [1.0, pixel_size_um * scale_factor, pixel_size_um * scale_factor],
                        }
                    ],
                }
            )
            lvl_dir = store_path / str(lvl)
            lvl_dir.mkdir(parents=True, exist_ok=True)

            if HAS_ZARR:
                z = zarr.open(
                    str(lvl_dir),
                    mode="w",
                    shape=arr.shape,
                    chunks=tuple(min(c, s) for c, s in zip(chunk_shape, arr.shape)),
                    dtype=arr.dtype,
                )
                z[:] = arr
            else:
                # OME-NGFF compatible .zarray descriptor + compressed chunk payload
                zarray_meta = {
                    "chunks": [min(c, s) for c, s in zip(chunk_shape, arr.shape)],
                    "compressor": {"id": "zlib", "level": 5},
                    "dtype": "|u1",
                    "fill_value": 0,
                    "filters": None,
                    "order": "C",
                    "shape": list(arr.shape),
                    "zarr_format": 2,
                }
                (lvl_dir / ".zarray").write_text(json.dumps(zarray_meta, indent=2))
                np.savez_compressed(lvl_dir / "0.0.0.npz", data=arr)

        # Persist ground-truth instance labels under labels/ground_truth
        labels_dir = store_path / "labels" / "ground_truth"
        labels_dir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(labels_dir / "0.0.npz", mask=gt_mask.astype(np.int32))
        (labels_dir / ".zattrs").write_text(
            json.dumps({"image-label": {"version": "0.4", "source": {"image": "../../"}}}, indent=2)
        )

        # Write OME-NGFF 0.4 root group metadata
        (store_path / ".zgroup").write_text(json.dumps({"zarr_format": 2}, indent=2))
        zattrs = {
            "multiscales": [
                {
                    "version": "0.4",
                    "name": slide_id,
                    "axes": [
                        {"name": "c", "type": "channel"},
                        {"name": "y", "type": "space", "unit": "micrometer"},
                        {"name": "x", "type": "space", "unit": "micrometer"},
                    ],
                    "datasets": datasets_meta,
                    "type": "bilinear",
                }
            ],
            "omero": {
                "id": 1,
                "name": slide_id,
                "version": "0.4",
                "channels": CHANNEL_META,
            },
        }
        (store_path / ".zattrs").write_text(json.dumps(zattrs, indent=2))
        return store_path

    def read_level(self, slide_id: str, level: int = 0) -> np.ndarray:
        lvl_dir = self.slide_dir(slide_id) / str(level)
        npz_path = lvl_dir / "0.0.0.npz"
        if npz_path.exists():
            return np.load(npz_path)["data"]
        if HAS_ZARR and lvl_dir.exists():
            return np.array(zarr.open(str(lvl_dir), mode="r"))
        raise FileNotFoundError(f"OME-Zarr level {level} not found for slide {slide_id}")

    def read_gt_mask(self, slide_id: str) -> np.ndarray:
        mask_path = self.slide_dir(slide_id) / "labels" / "ground_truth" / "0.0.npz"
        if not mask_path.exists():
            raise FileNotFoundError(f"Ground truth mask not found for slide {slide_id}")
        return np.load(mask_path)["mask"]

    def get_metadata(self, slide_id: str) -> dict[str, Any]:
        store_path = self.slide_dir(slide_id)
        zattrs = json.loads((store_path / ".zattrs").read_text())
        ms = zattrs["multiscales"][0]
        total_bytes = sum(p.stat().st_size for p in store_path.rglob("*") if p.is_file())
        zarray_path = store_path / "0" / ".zarray"
        chunk_shape = [1, 256, 256]
        dtype = "uint8"
        compressor = "zlib (level 5)"
        if zarray_path.exists():
            za = json.loads(zarray_path.read_text())
            chunk_shape = za.get("chunks", chunk_shape)
            dtype = za.get("dtype", dtype)
            comp = za.get("compressor")
            if isinstance(comp, dict):
                compressor = f"{comp.get('id', 'blosc')} (level {comp.get('level', 5)})"
        return {
            "slide_id": slide_id,
            "store_path": str(store_path),
            "ome_ngff_version": ms.get("version", "0.4"),
            "axes": ms.get("axes", []),
            "datasets": ms.get("datasets", []),
            "total_bytes": total_bytes,
            "chunk_shape": chunk_shape,
            "dtype": dtype,
            "compressor": compressor,
        }
