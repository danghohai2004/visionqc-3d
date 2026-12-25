"""Mạng nhỏ nhìn ảnh màu cùng bản đồ sai lệch để tìm chỗ đáng ngờ trên bề mặt.

Chỉ dùng khi huấn luyện, nên cần requirements-train.txt. Ở trạm kiểm tra, chương trình
C++ đọc file ONNX bằng OpenCV.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn

MAX_HEAT_MM = 2.0  # lệch hơn mức này thì phép đo hình dạng đã tự loại


def network_input(rgb: np.ndarray, heat: np.ndarray) -> np.ndarray:
    """Ghép ảnh màu (H, W, 3) uint8 và sai lệch (H, W) mm thành (4, H, W) float32."""
    color = rgb.astype(np.float32).transpose(2, 0, 1) / 255
    return np.concatenate([color, np.clip(heat, 0, MAX_HEAT_MM).astype(np.float32)[None]])


def _block(channels_in: int, channels_out: int) -> nn.Sequential:
    layers: list[nn.Module] = []
    for channels in (channels_in, channels_out):
        layers += [
            nn.Conv2d(channels, channels_out, 3, padding=1, bias=False),
            nn.BatchNorm2d(channels_out),
            nn.ReLU(inplace=True),
        ]
    return nn.Sequential(*layers)


class SurfaceNet(nn.Module):
    """U-Net bốn lần giảm cỡ; cạnh ảnh phải chia hết cho 16."""

    def __init__(self, base: int = 12) -> None:
        super().__init__()
        # 16 kênh chậm hơn mức 0,3 giây trên một nhân (docs/thu-nghiem/anh-mau-va-nguoi-xem.md)
        widths = [base * 2**level for level in range(5)]
        self.down = nn.ModuleList(map(_block, [4, *widths[:-1]], widths))
        self.pool = nn.MaxPool2d(2)
        self.up = nn.ModuleList(
            nn.ConvTranspose2d(2 * width, width, 2, stride=2) for width in widths[-2::-1]
        )
        self.merge = nn.ModuleList(_block(2 * width, width) for width in widths[-2::-1])
        self.head = nn.Conv2d(base, 1, 1)

    def forward(self, x: Tensor) -> Tensor:
        """(N, 4, H, W) → logit (N, 1, H, W)."""
        skips = []
        for level, block in enumerate(self.down):
            x = block(self.pool(x) if level else x)
            skips.append(x)
        for up, merge, skip in zip(self.up, self.merge, skips[-2::-1]):
            x = merge(torch.cat([up(x), skip], dim=1))
        return self.head(x)


def export_onnx(net: SurfaceNet, path: Path, size: tuple[int, int] = (400, 400)) -> None:
    """Ghi mạng ra file ONNX mà OpenCV 4.6 đọc được; đầu ra là xác suất."""
    # Bộ xuất trả mạng về chế độ của lớp bọc ngoài, nên lớp này phải theo đúng mạng.
    wrapped = nn.Sequential(net, nn.Sigmoid()).train(net.training)
    torch.onnx.export(
        wrapped,
        (torch.zeros(1, 4, *size, device=next(net.parameters()).device),),
        str(path),
        input_names=["image"],
        output_names=["probability"],
        opset_version=11,
        dynamo=False,  # bộ xuất mới mặc định ghi opset 18, mới hơn OpenCV 4.6
    )
