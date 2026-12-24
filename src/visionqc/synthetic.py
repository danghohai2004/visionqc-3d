"""Tạo lỗi và sự cố giả từ mẫu tốt thật, để đo khả năng của hệ thống.

``dent``, ``bump`` và ``cut`` dời điểm dọc trục camera (z). ``hollow`` và ``bulge``
dời theo pháp tuyến bề mặt, để lỗi giả không trùng hướng với phép đo. ``lost`` xoá
điểm, như khi cảm biến không trả về gì. Đầu vào và đầu ra là ảnh XYZ tính bằng mét.
"""

from __future__ import annotations

import numpy as np

from visionqc.baseline3d import Limits, read_scene
from visionqc.mvtec3d import valid_mask

KINDS = ("dent", "bump", "cut", "hollow", "bulge", "lost")


def _height_map(
    xyz: np.ndarray, limits: Limits
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mask vật, chiều cao (mm) và tọa độ mặt nền (mm) theo từng pixel."""
    scene = read_scene(xyz, limits)
    height = np.zeros(scene.valid.shape)
    height[scene.valid] = scene.points[:, 2]
    ground_xy = np.full((*scene.valid.shape, 2), np.inf)
    ground_xy[scene.valid] = scene.points[:, :2]
    return scene.mask(scene.clusters[0]), height, ground_xy


def _local_defect(
    xyz: np.ndarray, part: np.ndarray, center: tuple, kind: str, radius: float, depth: float
) -> tuple[np.ndarray, np.ndarray]:
    """Lỗi trong một hình cầu quanh ``center``, nên không phụ thuộc hướng nhìn."""
    distance = np.linalg.norm((xyz - xyz[center]).astype(np.float64), axis=-1) * 1000.0
    mask = part & (distance <= radius)
    out = xyz.copy()
    if kind == "lost":
        out[mask] = 0.0
        return out, mask
    patch = xyz[mask].astype(np.float64)
    normal = np.linalg.svd(patch - patch.mean(axis=0), full_matrices=False)[2][2]
    normal *= -np.sign(normal @ patch.mean(axis=0))  # hướng về camera ở gốc tọa độ
    move = depth * (1.0 - (distance[mask] / radius) ** 2) / 1000.0
    out[mask] += ((move if kind == "bulge" else -move)[:, None] * normal).astype(out.dtype)
    return out, mask


def add_defect(
    xyz: np.ndarray,
    kind: str,
    diameter: float,
    depth: float,
    rng: np.random.Generator,
    limits: Limits = Limits(),
) -> tuple[np.ndarray, np.ndarray]:
    """Thêm một lỗi tròn vào vị trí ngẫu nhiên, trả về ảnh mới và mask lỗi.

    ``cut`` bỏ hết vật liệu xuống tới mặt nền, ``lost`` làm mất hết điểm; cả hai
    không dùng ``depth``. ``hollow`` và ``bulge`` là chỏm cầu lõm và lồi.
    """
    if kind not in KINDS:
        raise ValueError(f"kind phải là một trong {KINDS}, nhận {kind!r}")
    part, height, ground_xy = _height_map(xyz, limits)
    allowed = part if kind == "cut" else part & (height > 5.0)
    center = tuple(rng.choice(np.argwhere(allowed)))
    if kind in ("hollow", "bulge", "lost"):
        return _local_defect(xyz, part, center, kind, diameter / 2, depth)
    distance = np.linalg.norm(ground_xy - ground_xy[center], axis=-1)
    mask = part & (distance <= diameter / 2)
    shift = {"dent": depth, "bump": -depth, "cut": height[mask]}[kind]
    out = xyz.copy()
    out[mask, 2] += shift / 1000.0
    return out, mask


def remeasure(xyz: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Mô phỏng đặt lại sản phẩm rồi đo lại: xoay, nghiêng, dịch, nhiễu, mất điểm."""
    valid = valid_mask(xyz)
    points = xyz[valid].astype(np.float64)
    center = points.mean(axis=0)
    a, b, c = np.radians(rng.uniform([-1, -1, -180], [1, 1, 180]))
    tilt_x = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    tilt_y = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    spin = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    points = (points - center) @ (spin @ tilt_y @ tilt_x).T + center
    points += rng.uniform(-0.005, 0.005, 3)
    points[:, 2] += rng.normal(0.0, 2e-5, len(points))
    points[rng.random(len(points)) < 0.005] = 0.0
    out = np.zeros_like(xyz)
    out[valid] = points
    return out


def empty_tray(
    xyz: np.ndarray, rng: np.random.Generator, limits: Limits = Limits()
) -> np.ndarray:
    """Bỏ sản phẩm ra khỏi khay."""
    part, height, _ = _height_map(xyz, limits)
    out = xyz.copy()
    out[part, 2] += height[part] / 1000.0
    return out


def foreign_block(
    xyz: np.ndarray, rng: np.random.Generator, limits: Limits = Limits()
) -> np.ndarray:
    """Đặt một khối 5×5 mm, cao 6 mm lên khay, tách khỏi sản phẩm."""
    part, _, ground_xy = _height_map(xyz, limits)
    part_xy = ground_xy[part][::20]
    rows, cols = part.shape
    while True:
        row, col = rng.integers(30, rows - 30), rng.integers(30, cols - 30)
        center = ground_xy[row, col]
        if np.isfinite(center).all() and (
            np.linalg.norm(part_xy - center, axis=1).min() > 8.0
        ):
            break
    block = np.abs(ground_xy - center).max(axis=-1) <= 2.5
    out = xyz.copy()
    out[block, 2] -= 0.006
    return out


def lose_points(
    xyz: np.ndarray, rng: np.random.Generator, limits: Limits = Limits()
) -> np.ndarray:
    """Cảm biến mất 40% số điểm trên sản phẩm."""
    part, _, _ = _height_map(xyz, limits)
    out = xyz.copy()
    out[part & (rng.random(part.shape) < 0.4)] = 0.0
    return out


def out_of_view(
    xyz: np.ndarray, rng: np.random.Generator, limits: Limits = Limits()
) -> np.ndarray:
    """Sản phẩm nằm lệch, một phần ra ngoài khung hình."""
    rows = np.flatnonzero(_height_map(xyz, limits)[0].any(axis=1))
    return xyz[int(rows.mean()) :].copy()


INPUT_PROBLEMS = {
    "no_part": empty_tray,
    "extra_object": foreign_block,
    "missing_points": lose_points,
    "part_out_of_view": out_of_view,
}
