"""
Synthetic Microscopy Acquisition Drift & Perturbation Suite.

Simulates realistic domain shifts encountered in high-throughput screening and
multi-site digital pathology to stress-test vision model robustness:
  - defocus_blur: optical Z-drift / out-of-focus PSF widening
  - illumination_vignette: uneven flat-field illumination across the FOV
  - shot_noise: low-exposure Poisson photon shot noise + sensor readout noise
  - channel_shift: chromatic aberration / lateral registration drift between channels
  - stain_attenuation: photobleaching / reagent signal decay
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter, shift


def apply_drift(
    image_cyx: np.ndarray,
    drift_type: str,
    severity: float,
    seed: int = 123,
) -> np.ndarray:
    """Apply a parameterized acquisition drift at severity in [0.0, 1.0]."""
    sev = float(np.clip(severity, 0.0, 1.0))
    if drift_type == "none" or sev <= 1e-6:
        return image_cyx.copy()

    img = image_cyx.astype(np.float32).copy()
    c, h, w = img.shape
    rng = np.random.default_rng(seed)

    if drift_type == "defocus_blur":
        sigma = 0.6 + 4.8 * sev
        for ch in range(c):
            img[ch] = gaussian_filter(img[ch], sigma=sigma)

    elif drift_type == "illumination_vignette":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cy, cx = h * 0.42, w * 0.58
        dist = np.sqrt(((yy - cy) / (h * 0.62)) ** 2 + ((xx - cx) / (w * 0.62)) ** 2)
        atten = np.clip(1.0 - (0.85 * sev) * (dist**1.7), 0.08, 1.0)
        for ch in range(c):
            img[ch] *= atten

    elif drift_type == "shot_noise":
        # Low photon count Poisson noise + Gaussian readout noise
        scale = max(0.08, 1.0 - 0.82 * sev)
        noisy = rng.poisson(np.clip(img * scale, 0.0, 255.0)) / scale
        readout = rng.normal(0.0, 28.0 * sev, size=img.shape)
        img = noisy + readout

    elif drift_type == "channel_shift":
        # Chromatic aberration: shift GFP and TRITC relative to DAPI
        dy_gfp, dx_gfp = 5.0 * sev, -4.0 * sev
        dy_tritc, dx_tritc = -4.5 * sev, 6.0 * sev
        img[1] = shift(img[1], shift=(dy_gfp, dx_gfp), order=1, mode="nearest")
        img[2] = shift(img[2], shift=(dy_tritc, dx_tritc), order=1, mode="nearest")

    elif drift_type == "stain_attenuation":
        # Photobleaching decay + elevated background haze
        decay = 1.0 - 0.72 * sev
        img = img * decay + (14.0 * sev)

    return np.clip(img, 0, 255).astype(np.uint8)
