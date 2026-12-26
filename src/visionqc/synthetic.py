"""Tạo lỗi và sự cố giả từ mẫu tốt thật, để đo khả năng của hệ thống.

``dent``, ``bump`` và ``cut`` dời điểm dọc trục camera (z). ``hollow`` và ``bulge``
dời theo pháp tuyến bề mặt, để lỗi giả không trùng hướng với phép đo. ``lost`` xoá
điểm, như khi cảm biến không trả về gì. Đầu vào và đầu ra là ảnh XYZ tính bằng mét.
``paint_defect`` tạo vết trên ảnh màu, không đổi hình dạng. ``shade`` tô lại sáng tối của ảnh
màu cho khớp với hình dạng đã đổi.
"""

from __future__ import annotations

import numpy as np

from visionqc.baseline3d import Limits, read_scene
from visionqc.mvtec3d import valid_mask

KINDS = ("dent", "bump", "cut", "hollow", "bulge", "lost")
SURFACE_KINDS = ("stain", "patch", "rough", "scratch")
SCRATCH_WIDTH_MM = 0.5
MAX_SHADE = 3.0  # một chỗ sáng lên hoặc tối đi nhiều nhất chừng này lần
LIGHTS = ("fitted", "soft", "glossy")  # kiểu sáng của shade
GLOSS, SHININESS = 0.6, 40  # vệt loá: độ mạnh so với độ sáng trung bình, độ gọn


def height_map(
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
    part, height, ground_xy = height_map(xyz, limits)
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


def _pixel_step(pixels: np.ndarray, xy: np.ndarray) -> float:
    """Khoảng cách trung vị (mm) giữa hai pixel kề nhau trên cùng một hàng."""
    adjacent = (np.diff(pixels, axis=0) == (0, 1)).all(axis=1)
    steps = np.linalg.norm(np.diff(xy, axis=0)[adjacent], axis=1)
    return float(np.median(steps)) if len(steps) else np.nan


def _depth_inside(
    offset: np.ndarray, kind: str, size_mm: float, rng: np.random.Generator
) -> np.ndarray:
    """Khoảng cách (mm) từ mỗi điểm tới viền vết, dương ở bên trong."""
    if kind == "scratch":
        angle = rng.uniform(0, np.pi)
        direction = np.array([np.cos(angle), np.sin(angle)])
        beyond = np.maximum(np.abs(offset @ direction) - size_mm / 2, 0)
        across = offset @ [-direction[1], direction[0]]
        return SCRATCH_WIDTH_MM / 2 - np.hypot(beyond, across)
    edge = np.full(len(offset), size_mm / 2)
    if kind != "rough":  # viền méo: cộng vài sóng chạy quanh đường tròn
        angle = np.arctan2(offset[:, 1], offset[:, 0])
        for waves in (2, 3, 4):
            edge *= 1 + rng.uniform(0, 0.1) * np.cos(waves * angle + rng.uniform(0, 2 * np.pi))
    return edge - np.linalg.norm(offset, axis=1)


def _grain(shape: tuple[int, int], rng: np.random.Generator) -> np.ndarray:
    """Nhiễu hạt to cỡ hai pixel, độ lệch chuẩn 1."""
    noise = _smooth(rng.normal(size=shape))
    return noise / noise.std()


def _smooth(image: np.ndarray) -> np.ndarray:
    """Trung bình có trọng số với tám pixel kề."""
    for axis in (0, 1):
        image = (np.roll(image, 1, axis) + 2 * image + np.roll(image, -1, axis)) / 4
    return image


def _normals(xyz: np.ndarray, part: np.ndarray) -> np.ndarray:
    """Hướng bề mặt của từng pixel trên vật, hướng về camera."""
    points = np.where(part[..., None], xyz.astype(np.float64), 0.0)
    share = part.astype(np.float64)
    for _ in range(2):  # làm mượt chỉ bằng các điểm trên vật, để khay không kéo lệch mép
        points, share = _smooth(points), _smooth(share)
    points /= np.maximum(share, 1e-9)[..., None]
    normal = np.cross(np.gradient(points, axis=1), np.gradient(points, axis=0))[part]
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-15)
    return normal * np.where(normal[:, 2:] > 0, -1.0, 1.0)


def _brightness(normal: np.ndarray, fit: np.ndarray, mean: float, light: str) -> np.ndarray:
    # Hàm bậc nhất có thể cho số âm ở chỗ khuất sáng.
    plain = np.maximum(fit[0] + normal @ fit[1:], mean / 10)
    if light == "soft":
        return np.sqrt(plain)
    if light == "glossy":
        between = fit[1:] / np.linalg.norm(fit[1:]) + [0.0, 0.0, -1.0]  # giữa đèn và camera
        between /= np.linalg.norm(between)
        return plain + GLOSS * mean * np.maximum(normal @ between, 0) ** SHININESS
    return plain


def shade(
    rgb: np.ndarray,
    before: np.ndarray,
    after: np.ndarray,
    limits: Limits = Limits(),
    light: str = "fitted",
) -> np.ndarray:
    """Ảnh màu khi bề mặt đổi từ ``before`` sang ``after``: chỗ đổi hướng thì sáng tối khác đi.

    Độ sáng theo hướng bề mặt được khớp trên chính ảnh này, nên không cần biết vị trí đèn. Chỉ là
    ước tính, không có bóng đổ. ``soft`` là đèn mờ, sáng tối đổi ít hơn; ``glossy`` là bề mặt bóng, có
    thêm vệt loá. ``after`` phải còn đủ điểm, nên không dùng cho ``lost``.
    """
    if light not in LIGHTS:
        raise ValueError(f"light phải là một trong {LIGHTS}, nhận {light!r}")
    part, _, _ = height_map(before, limits)
    old, new = _normals(before, part), _normals(after, part)
    seen = rgb[part].mean(axis=1)
    fit = np.linalg.lstsq(np.column_stack([np.ones(len(old)), old]), seen, rcond=None)[0]
    ratio = _brightness(new, fit, seen.mean(), light) / _brightness(old, fit, seen.mean(), light)
    out = rgb.copy()
    colour = rgb[part] * np.clip(ratio, 1 / MAX_SHADE, MAX_SHADE)[:, None]
    out[part] = np.clip(np.round(colour), 0, 255).astype(np.uint8)
    return out


def paint_defect(
    rgb: np.ndarray,
    part: np.ndarray,
    ground_xy: np.ndarray,
    kind: str,
    size_mm: float,
    rng: np.random.Generator,
    donor: tuple[np.ndarray, np.ndarray] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Thêm một vết vào vị trí ngẫu nhiên trên ảnh màu, trả về ảnh mới và mask vết.

    ``stain`` là vết đổi màu, ``patch`` là mảnh bề mặt lấy từ chỗ khác, ``rough`` là
    vết sần, ``scratch`` là vết xước dài ``size_mm``; các kiểu khác thì ``size_mm`` là
    đường kính. ``part`` và ``ground_xy`` lấy từ ``height_map``. ``donor`` là ảnh màu và
    mask vật để lấy mảnh cho ``patch``; bỏ trống thì lấy từ chính ảnh này.
    """
    if kind not in SURFACE_KINDS:
        raise ValueError(f"kind phải là một trong {SURFACE_KINDS}, nhận {kind!r}")
    pixels, xy = np.argwhere(part), ground_xy[part]
    pixel_mm = _pixel_step(pixels, xy)
    source, source_part = (rgb, part) if donor is None else donor
    source_pixels = np.argwhere(source_part)
    nominal = size_mm * SCRATCH_WIDTH_MM if kind == "scratch" else np.pi * size_mm**2 / 4
    for _ in range(200):
        center = rng.integers(len(pixels))
        depth = _depth_inside(xy - xy[center], kind, size_mm, rng)
        inside = depth > 0
        if kind == "patch":
            move = rng.choice(source_pixels) - pixels[center]
            if np.linalg.norm(move) * pixel_mm < size_mm:
                continue
            origin = pixels[inside] + move
            on_source = ((origin >= 0) & (origin < source_part.shape)).all(axis=1)
            on_source[on_source] = source_part[tuple(origin[on_source].T)]
            inside[inside] = on_source
        if inside.sum() * pixel_mm**2 >= nominal / 2:
            break
    else:
        raise ValueError(f"không đặt được vết {kind} cỡ {size_mm} mm lên vật")

    where = tuple(pixels[inside].T)
    color = rgb[where].astype(np.float64)
    # Viền mờ dần, độ mờ ngẫu nhiên, để mạng không học cách tìm viền cắt gọn.
    blend = np.clip(depth[inside] / rng.uniform(0.1, 1.0), 0, 1)[:, None]
    if kind == "stain":
        strength = rng.uniform(0.15, 0.60) + rng.uniform(-0.05, 0.05, 3)
        color *= 1 + rng.choice([-1, 1]) * strength * blend
    elif kind == "patch":
        color += (source[tuple((pixels[inside] + move).T)] - color) * blend
    elif kind == "rough":
        color *= 1 + 0.2 * _grain(part.shape, rng)[where][:, None]
    else:
        color *= rng.choice([0.7, 1.3])
    out = rgb.copy()
    out[where] = np.clip(np.round(color), 0, 255).astype(np.uint8)
    mask = np.zeros_like(part)
    mask[where] = True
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
    part, height, _ = height_map(xyz, limits)
    out = xyz.copy()
    out[part, 2] += height[part] / 1000.0
    return out


def foreign_block(
    xyz: np.ndarray, rng: np.random.Generator, limits: Limits = Limits()
) -> np.ndarray:
    """Đặt một khối 5×5 mm, cao 6 mm lên khay, tách khỏi sản phẩm."""
    part, _, ground_xy = height_map(xyz, limits)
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
    part, _, _ = height_map(xyz, limits)
    out = xyz.copy()
    out[part & (rng.random(part.shape) < 0.4)] = 0.0
    return out


def out_of_view(
    xyz: np.ndarray, rng: np.random.Generator, limits: Limits = Limits()
) -> np.ndarray:
    """Sản phẩm nằm lệch, một phần ra ngoài khung hình."""
    rows = np.flatnonzero(height_map(xyz, limits)[0].any(axis=1))
    return xyz[int(rows.mean()) :].copy()


INPUT_PROBLEMS = {
    "no_part": empty_tray,
    "extra_object": foreign_block,
    "missing_points": lose_points,
    "part_out_of_view": out_of_view,
}
