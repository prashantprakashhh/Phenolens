"""
PyTorch / MONAI 2D UNet for Fluorescence Nuclear Instance Segmentation.

Predicts a 2-channel dense map from a 3-channel (DAPI, GFP, TRITC) stack:
  - Channel 0: Foreground nuclear logits (trained with BCEWithLogitsLoss)
  - Channel 1: Normalized intra-nuclear distance map (trained with SmoothL1Loss)
"""

from __future__ import annotations

import torch
import torch.nn as nn

try:
    from monai.networks.nets import UNet as MonaiUNet
    HAS_MONAI = True
except ImportError:
    HAS_MONAI = False


def get_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


class NucleiUNet2D(nn.Module):
    def __init__(self, in_channels: int = 3, out_channels: int = 2) -> None:
        super().__init__()
        if HAS_MONAI:
            self.net = MonaiUNet(
                spatial_dims=2,
                in_channels=in_channels,
                out_channels=out_channels,
                channels=(16, 32, 64, 128),
                strides=(2, 2, 2),
                num_res_units=2,
                norm="BATCH",
            )
        else:
            # Lightweight pure-PyTorch fallback if MONAI is absent
            self.net = nn.Sequential(
                nn.Conv2d(in_channels, 32, kernel_size=3, padding=1),
                nn.BatchNorm2d(32),
                nn.ReLU(inplace=True),
                nn.Conv2d(32, 32, kernel_size=3, padding=1),
                nn.BatchNorm2d(32),
                nn.ReLU(inplace=True),
                nn.Conv2d(32, out_channels, kernel_size=1),
            )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)