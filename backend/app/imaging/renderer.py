"""
Multi-channel Fluorescence LUT Compositor & Segmentation Overlay Renderer.

Composites (C, H, W) uint8 stacks into RGB PNG bytes with independent channel
gain controls and optional crisp segmentation contour + translucent mask overlays.
"""

from __future__ import annotations

import io
import numpy as np
from PIL import Image
from skimage.segmentation import find_boundaries


# Clinical microscopy LUTs (RGB multipliers)
LUT_DAPI = np.array([0.23, 0.51, 0.98], dtype=np.float32)   # Cobalt Blue
LUT_GFP = np.array([0.08, 0.78, 0.52], dtype=np.float32)    # Emerald Green
LUT_TRITC = np.array([0.94, 0.27, 0.27], dtype=np.float32)  # Crimson Red

OVERLAY_COLORS = {
    "gt": np.array([250, 204, 21], dtype=np.float32),              # Amber-400
    "cellpose_cyto3": np.array([56, 189, 248], dtype=np.float32),  # Sky-400
    "microsam_vit_b": np.array([192, 132, 252], dtype=np.float32), # Violet-400
    "unet_2d_baseline": np.array([251, 146, 60], dtype=np.float32),# Orange-400
}


def render_composite_png(
    image_cyx: np.ndarray,
    dapi_gain: float = 1.0,
    gfp_gain: float = 1.0,
    tritc_gain: float = 1.0,
    overlay_mask: np.ndarray | None = None,
    overlay_key: str = "cellpose_cyto3",
    overlay_opacity: float = 0.45,
    highlight_cell_id: int | None = None,
) -> bytes:
    """Render composite fluorescence image + optional segmentation mask boundaries as PNG."""
    _, h, w = image_cyx.shape
    canvas = np.zeros((h, w, 3), dtype=np.float32)

    if dapi_gain > 0:
        canvas += image_cyx[0][:, :, None].astype(np.float32) * dapi_gain * LUT_DAPI
    if gfp_gain > 0:
        canvas += image_cyx[1][:, :, None].astype(np.float32) * gfp_gain * LUT_GFP
    if tritc_gain > 0:
        canvas += image_cyx[2][:, :, None].astype(np.float32) * tritc_gain * LUT_TRITC

    canvas = np.clip(canvas, 0, 255)

    if overlay_mask is not None and overlay_opacity > 0:
        color = OVERLAY_COLORS.get(overlay_key, OVERLAY_COLORS["cellpose_cyto3"])
        fg = overlay_mask > 0
        fill_alpha = float(np.clip(overlay_opacity * 0.28, 0.0, 0.45))
        canvas[fg] = canvas[fg] * (1.0 - fill_alpha) + color * fill_alpha

        boundaries = find_boundaries(overlay_mask, mode="inner")
        border_alpha = float(np.clip(overlay_opacity * 1.45, 0.35, 1.0))
        canvas[boundaries] = canvas[boundaries] * (1.0 - border_alpha) + color * border_alpha

        if highlight_cell_id is not None and highlight_cell_id > 0:
            sel = overlay_mask == highlight_cell_id
            if np.any(sel):
                sel_bound = find_boundaries(sel, mode="outer") | find_boundaries(sel, mode="inner")
                canvas[sel] = canvas[sel] * 0.65 + np.array([255.0, 255.0, 255.0]) * 0.35
                canvas[sel_bound] = np.array([255.0, 255.0, 255.0])

    img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=3)
    return buf.getvalue()
