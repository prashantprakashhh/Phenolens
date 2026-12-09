"""
Train the PyTorch/MONAI 2D UNet for nuclear instance segmentation.

Usage:
    cd backend
    python train_unet.py --epochs 12 --samples 96
"""

from __future__ import annotations

import argparse
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset

from app.imaging.drift import apply_drift
from app.imaging.generator import COMPOUND_PROFILES, generate_microscopy_slide
from app.imaging.unet import NucleiUNet2D, get_device


def build_target_maps(gt_mask: np.ndarray) -> np.ndarray:
    """Compute [foreground_binary, normalized_distance_map] of shape (2, H, W)."""
    fg = (gt_mask > 0).astype(np.float32)
    dist = np.zeros_like(fg, dtype=np.float32)
    for cid in np.unique(gt_mask):
        if cid == 0:
            continue
        cell = gt_mask == cid
        d = ndi.distance_transform_edt(cell).astype(np.float32)
        m = float(d.max())
        if m > 0:
            dist[cell] = d[cell] / m
    return np.stack([fg, dist], axis=0)


class MicroscopyDataset(Dataset):
    def __init__(self, n_samples: int = 96, size: int = 256, seed_offset: int = 1000) -> None:
        self.samples: list[tuple[np.ndarray, np.ndarray]] = []
        compounds = list(COMPOUND_PROFILES.keys())
        drifts = ["none", "none", "defocus_blur", "illumination_vignette", "shot_noise"]
        rng = np.random.default_rng(seed_offset)

        for i in range(n_samples):
            comp = compounds[i % len(compounds)]
            density = ["low", "medium", "high"][i % 3]
            img, gt_mask, _ = generate_microscopy_slide(
                size=size, compound=comp, density=density, seed=seed_offset + i
            )
            drift = drifts[i % len(drifts)]
            if drift != "none":
                img = apply_drift(img, drift, severity=float(rng.uniform(0.15, 0.45)), seed=i)
            x = img.astype(np.float32) / 255.0
            y = build_target_maps(gt_mask)
            self.samples.append((x, y))

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        x, y = self.samples[idx]
        return torch.from_numpy(x), torch.from_numpy(y)


def train(epochs: int, n_samples: int, batch_size: int, out_path: Path) -> None:
    device = get_device()
    print(f"[PhenoLens] Training NucleiUNet2D on device: {device}")
    print(f"[PhenoLens] Generating {n_samples} fluorescence training tiles (256x256)...")

    ds = MicroscopyDataset(n_samples=n_samples, size=256)
    loader = DataLoader(ds, batch_size=batch_size, shuffle=True)

    model = NucleiUNet2D(in_channels=3, out_channels=2).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    bce_loss = nn.BCEWithLogitsLoss()
    l1_loss = nn.SmoothL1Loss()

    model.train()
    for epoch in range(1, epochs + 1):
        running_loss = 0.0
        for x, y in loader:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            pred = model(x)
            loss_fg = bce_loss(pred[:, 0], y[:, 0])
            loss_dist = l1_loss(torch.sigmoid(pred[:, 1]), y[:, 1])
            loss = loss_fg + 1.5 * loss_dist
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item()) * x.size(0)
        avg_loss = running_loss / len(ds)
        print(f"  Epoch {epoch:02d}/{epochs} | Loss: {avg_loss:.4f}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), out_path)
    print(f"[PhenoLens] Saved trained UNet weights -> {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--samples", type=int, default=96)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--out", type=Path, default=Path("weights/unet_nuclei.pt"))
    args = parser.parse_args()
    train(args.epochs, args.samples, args.batch_size, args.out)