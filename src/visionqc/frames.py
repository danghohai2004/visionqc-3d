"""Ghép nhiều ảnh quét thật của từng sản phẩm thành một khung hình.

Khung ghép không phải ảnh băng chuyền thật: khay phẳng, không có bóng của sản phẩm này đổ
lên sản phẩm kia, và mỗi sản phẩm được chụp từ giữa ảnh của nó.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from visionqc.baseline3d import Limits, read_scene
from visionqc.mvtec3d import valid_mask

MARGIN = 24  # pixel khay thật giữ lại quanh vật, để gợn và bóng che sát vật còn nguyên
DISTANCE = 500.0  # mm từ camera tới khay
TRAY_NOISE = 0.05  # mm


def turn_part(xyz: np.ndarray, turns: int) -> np.ndarray:
    """Xoay cả ảnh quét ``turns`` góc vuông, như khi xoay camera quanh trục nhìn."""
    turned = np.rot90(xyz, turns).copy()
    for _ in range(turns % 4):  # rot90 đưa cột thành hàng ngược: (x, y) → (y, −x)
        turned[..., :2] = np.stack([turned[..., 1], -turned[..., 0]], axis=-1)
    return turned


def compose_frame(
    parts: Sequence[np.ndarray],
    cells: tuple[int, int],
    cell: int,
    turns: Sequence[int],
    gap: int | None = None,
    limits: Limits = Limits(),
) -> tuple[np.ndarray, list[np.ndarray]]:
    """Đặt mỗi sản phẩm vào giữa một ô vuông ``cell`` pixel, theo hàng rồi theo cột.

    Trả về ảnh XYZ (mét) và tâm (hàng, cột) của từng sản phẩm. ``gap`` dời sản phẩm thứ hai
    theo chiều ngang tới khi khe hẹp nhất giữa nó và sản phẩm thứ nhất, tính trên cùng một
    hàng pixel, đúng bằng ``gap``; số âm là đè lên nhau, chỗ đè lấy bề mặt cao hơn.
    """
    shape = (cells[0] * cell, cells[1] * cell)
    pasted, step = [], None
    for i, (xyz, turn) in enumerate(zip(parts, turns)):
        scene = read_scene(turn_part(xyz, turn), limits)
        points = np.zeros((*scene.valid.shape, 3))
        points[scene.valid] = scene.points
        pixels = np.argwhere(scene.valid)
        # Bước (mm) theo hàng và cột trên mặt khay của ảnh này.
        tray = scene.points[:, 2] < 2.0
        design = np.column_stack([pixels, np.ones(len(pixels))])
        fit = np.linalg.lstsq(design[tray], scene.points[tray][:, :2], rcond=None)[0]
        step = fit[:2] if step is None else step
        part = scene.mask(scene.clusters[0])
        where = np.argwhere(part)
        low = np.maximum(where.min(axis=0) - MARGIN, 0)
        high = np.minimum(where.max(axis=0) + MARGIN + 1, part.shape)
        window = tuple(slice(a, b) for a, b in zip(low, high))
        middle = (where.min(axis=0) + where.max(axis=0)) / 2
        target = np.array([(i // cells[1] + 0.5) * cell, (i % cells[1] + 0.5) * cell])
        pasted.append(
            {
                "points": points[window], "valid": scene.valid[window], "part": part[window],
                "corner": np.round(target - middle).astype(int) + low,
                "anchor": np.append(low, 1.0) @ fit,  # tọa độ khay của góc cửa sổ
            }
        )
    if gap is not None:
        pasted[1]["corner"][1] -= _gap_between(*pasted[:2]) - gap

    grid = np.stack(np.indices(shape), axis=-1).astype(float)
    frame = np.dstack([grid @ step, np.random.default_rng(0).normal(0, TRAY_NOISE, shape)])
    valid, owned = np.ones(shape, dtype=bool), np.zeros(shape, dtype=bool)
    centres = []
    for item in pasted:
        rows, cols = item["points"].shape[:2]
        row, col = item["corner"]
        if row < 0 or col < 0 or row + rows > shape[0] or col + cols > shape[1]:
            raise ValueError("Ô quá nhỏ: sản phẩm nằm ngoài khung")
        window = (slice(row, row + rows), slice(col, col + cols))
        moved = item["points"].copy()
        moved[..., :2] += item["corner"] @ step - item["anchor"]
        # Khay và bóng che của sản phẩm này không được xoá sản phẩm đã đặt trước.
        higher = item["part"] & (moved[..., 2] > np.where(valid[window], frame[window][..., 2], 0))
        write = np.where(owned[window], higher, True)
        frame[window][write] = moved[write]
        valid[window] = np.where(write, item["valid"], valid[window])
        owned[window] |= item["part"]
        centres.append(np.argwhere(item["part"]).mean(axis=0) + item["corner"])
    # Trở lại hệ camera bằng phép quay (x, z đổi dấu), giữ nguyên chiều đặt trên ảnh.
    camera = (frame * [-1.0, 1.0, -1.0] + [0.0, 0.0, DISTANCE]) / 1000.0
    camera[~valid] = 0.0
    camera = camera.astype(np.float32)
    assert (valid_mask(camera) == valid).all()
    return camera, centres


def _gap_between(left: dict, right: dict) -> int:
    """Số pixel trống ít nhất giữa hai sản phẩm trên cùng một hàng."""
    first = min(left["corner"][0], right["corner"][0])
    last = max(item["corner"][0] + len(item["part"]) for item in (left, right))
    gaps = []
    for row in range(first, last):
        spans = []
        for item in (left, right):
            line = row - item["corner"][0]
            if 0 <= line < len(item["part"]) and item["part"][line].any():
                spans.append(np.flatnonzero(item["part"][line])[[0, -1]] + item["corner"][1])
        if len(spans) == 2:
            gaps.append(spans[1][0] - spans[0][1] - 1)
    return min(gaps)
