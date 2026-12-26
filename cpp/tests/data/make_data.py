"""Tạo các mạng nhỏ và kết quả mẫu cho test C++. Chỉ cần chạy lại khi đổi cách tính bên Python.

    .venv/bin/python cpp/tests/data/make_data.py     # cần requirements-train.txt

Các mạng này không học từ bộ ảnh nào: hoặc có trọng số ngẫu nhiên, hoặc được đặt bằng tay.
"""

import sys
from pathlib import Path

import numpy as np
import tifffile
import torch
from torch import nn

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "src"), str(HERE.parents[2] / "tests")]

from scenes import make_scene  # noqa: E402
from visionqc.appearance import SurfaceNet, export_onnx, probability  # noqa: E402
from visionqc.baseline3d import read_scene  # noqa: E402
from visionqc.inspection import part_region, surface_score  # noqa: E402


def marker(red: float, bias: float) -> nn.Module:
    """Xác suất chỉ phụ thuộc kênh đỏ của chính pixel đó: sigmoid(red × đỏ + bias)."""
    net = nn.Conv2d(4, 1, 1)
    with torch.no_grad():
        net.weight[:] = torch.tensor([red, 0.0, 0.0, 0.0])[None, :, None, None]
        net.bias[:] = bias
    return net.eval()


def tiny(seed: int) -> nn.Module:
    torch.manual_seed(seed)
    net = SurfaceNet(base=2)
    nn.init.constant_(net.head.bias, 0.1 * seed)  # trùng nhau thì bộ xuất gộp lại, OpenCV không đọc được
    # Mạng chưa học cho mọi pixel gần như cùng một số. Lấy thống kê của lớp chuẩn hoá từ một
    # lượt ảnh ngẫu nhiên thì các pixel mới khác nhau đủ để so sánh.
    for module in net.modules():
        if isinstance(module, nn.BatchNorm2d):
            module.momentum = 1.0
    with torch.no_grad():
        net.train()(torch.rand(8, 4, 64, 64))
    return net.eval()


red = [marker(20.0, -15.0)]
export_onnx(red, HERE / "marker.onnx", (200, 200))
export_onnx([*red, marker(0.0, 0.0)], HERE / "pair.onnx", (200, 200))  # mạng thứ hai luôn ra 0,5
export_onnx([marker(float("nan"), 0.0)], HERE / "nan.onnx", (200, 200))

# Nhìn trung bình 41×41 pixel quanh mỗi điểm, nên bị ảnh hưởng bởi phần ảnh ngoài vật.
wide = nn.Sequential(nn.AvgPool2d(41, 1, 20), marker(40.0, -22.0)).eval()
export_onnx([wide], HERE / "wide.onnx", (200, 200))

nets = [tiny(seed) for seed in range(3)]
row, col = np.indices((64, 64))
rgb = np.stack([row + col, 5 * col, 3 * row], axis=-1).astype(np.uint8)  # uint8 tự lấy mod 256
expected = probability(nets, rgb, 0.01 * (row * col % 300))
assert np.ptp(expected) > 0.3, "kết quả quá phẳng để so sánh"
export_onnx(nets, HERE / "tiny.onnx", (64, 64))
tifffile.imwrite(HERE / "tiny_expected.tiff", expected)

# Vết xước rộng 2 pixel, bắt đầu từ ngoài vật; phần ngoài vật đỏ hơn nhưng không được tính.
image = np.full((200, 200, 3), 120, np.uint8)
image[70:101, 100:102, 0] = 250 - 2 * np.arange(31)[:, None]
scene = read_scene(make_scene())
region = part_region(scene.mask(scene.clusters[0]))
score = surface_score(probability(red, image, np.zeros((200, 200))), region)
print(f"Điểm của vết xước, chép vào ThinScratchIsScoredLikeInPython: {score:.6f}")
