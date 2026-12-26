"""Kiểm tra một sản phẩm: OK, NG hoặc không đo được.

Nguyên tắc: chỉ báo OK khi phép đo đáng tin. Đầu vào bất thường cho kết quả
UNMEASURABLE kèm lý do để người vận hành xử lý, không bị tính là sản phẩm lỗi.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np
import open3d as o3d
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image

from visionqc.baseline3d import (
    Limits,
    Scene,
    Template,
    deviation_map,
    read_scene,
)
from visionqc.mvtec3d import valid_mask

# Giới hạn đầu vào, chọn trên 322 mẫu tốt của train + validation.
MIN_VALID_SHARE = 0.5  # mẫu tốt: ≥ 0,98
MIN_OBJECT_HEIGHT = 4.0  # mặt khay gợn tới 2,9 mm, nên vật phải cao hơn mức này
MIN_OBJECT_PIXELS = 50  # cụm nhỏ hơn là điểm bay (mẫu tốt có tới 12 pixel)

SURFACE_PIXELS = 25  # khoảng 1 mm²: vài pixel lẻ không đủ để nghi ngờ
DEAD_GAP = 40  # mức xám; ảnh sạch có trung bình 1–3 pixel như vậy, phần lớn là bụi trên khay
TILE_MARGIN = 8  # pixel; mạng cần thấy một chút khay quanh vật


class Verdict(str, Enum):
    OK = "OK"
    REVIEW = "REVIEW"  # chỉ chương trình C++ có ngưỡng xem
    NG = "NG"
    UNMEASURABLE = "UNMEASURABLE"


@dataclass(frozen=True)
class Defect:
    """Một vùng sai lệch vượt ngưỡng."""

    row: int
    col: int
    peak_mm: float
    size_mm: float  # đường kính tương đương của vùng vượt ngưỡng


@dataclass(frozen=True)
class Inspection:
    verdict: Verdict
    reason: str
    score_mm: float | None = None
    defects: list[Defect] = field(default_factory=list)
    heat: np.ndarray | None = None


def _unmeasurable(reason: str) -> Inspection:
    return Inspection(Verdict.UNMEASURABLE, reason)


def _is_object(scene: Scene, cluster: np.ndarray) -> bool:
    if len(cluster) < MIN_OBJECT_PIXELS:
        return False
    return np.percentile(scene.points[cluster, 2], 95) > MIN_OBJECT_HEIGHT


def _regions(pixels: np.ndarray) -> np.ndarray:
    """Nhãn vùng liên thông 8 hướng của từng pixel (N, 2)."""
    # DBSCAN bán kính 1,5 pixel, mọi điểm đều là lõi, chính là phép gom này.
    cloud = o3d.geometry.PointCloud(
        o3d.utility.Vector3dVector(np.column_stack([pixels, np.zeros(len(pixels))]))
    )
    return np.array(cloud.cluster_dbscan(1.5, 1), dtype=int)


def _without_specks(mask: np.ndarray) -> np.ndarray:
    """Bỏ các đốm hẹp hơn 3 pixel (phép mở 3×3)."""
    core = sliding_window_view(np.pad(mask, 1, constant_values=True), (3, 3)).all((-1, -2))
    return sliding_window_view(np.pad(core, 1), (3, 3)).any((-1, -2))


def part_region(part: np.ndarray) -> np.ndarray:
    """Từ pixel đầu tới pixel cuối của vật trên mỗi hàng, kể cả chỗ mất điểm ở giữa."""
    from_left = np.maximum.accumulate(part, axis=1)
    from_right = np.maximum.accumulate(part[:, ::-1], axis=1)[:, ::-1]
    return from_left & from_right


def network_tile(part: np.ndarray, side: int) -> tuple[slice, slice]:
    """Phần ảnh đưa cho mạng: ô vuông cạnh ``side`` có vật ở giữa, không ra ngoài ảnh.

    Vật không vừa ô thì lấy cả ảnh. Phải giống network_tile trong cpp/src/inspector.cpp.
    """
    spans = [np.flatnonzero(part.any(axis=other)) for other in (1, 0)]
    lengths = [int(span[-1] - span[0] + 1) for span in spans]
    if max(lengths) + 2 * TILE_MARGIN > side or side > min(part.shape):
        return slice(0, part.shape[0]), slice(0, part.shape[1])
    starts = [
        min(max(int(span[0]) + length // 2 - side // 2, 0), total - side)
        for span, length, total in zip(spans, lengths, part.shape)
    ]
    return slice(starts[0], starts[0] + side), slice(starts[1], starts[1] + side)


def surface_score(probability: np.ndarray, region: np.ndarray) -> float:
    """Điểm bề mặt: trung bình của SURFACE_PIXELS pixel đáng ngờ nhất trong vùng vật.

    Không lấy trung bình trong ô vuông, vì vết xước chỉ rộng hai pixel không lấp đầy ô.
    """
    worst = np.sort(probability[region].astype(np.float64))[-SURFACE_PIXELS:]
    return float(worst.sum() / SURFACE_PIXELS)


def repair_dead_pixels(rgb: np.ndarray) -> np.ndarray:
    """Vá các điểm ảnh chết: pixel khác hẳn mọi pixel kề, trừ nhiều nhất một, lấy trung vị của chúng.

    Vết xước mảnh một pixel vẫn được giữ, vì nó có hai pixel kề giống nó. Phải giống
    repair_dead_pixels trong cpp/src/surface.cpp.
    """
    padded = np.pad(rgb.astype(np.int16), ((1, 1), (1, 1), (0, 0)), mode="reflect")
    height, width = rgb.shape[:2]
    beside = np.stack(
        [
            padded[row : row + height, col : col + width]
            for row in range(3)
            for col in range(3)
            if (row, col) != (1, 1)
        ]
    )
    pixel = rgb.astype(np.int16)
    not_darker = (beside >= pixel - DEAD_GAP).sum(axis=0)
    not_brighter = (beside <= pixel + DEAD_GAP).sum(axis=0)
    dead = (np.minimum(not_darker, not_brighter) < 2).any(axis=-1)
    out = rgb.copy()
    out[dead] = np.sort(beside[:, dead], axis=0)[3:5].sum(axis=0) // 2
    return out


def brightness(rgb: np.ndarray, part: np.ndarray) -> float:
    """Độ xám trung vị trên vật, để nhận ra đèn tắt hoặc ảnh cháy sáng."""
    return float(np.median(np.asarray(Image.fromarray(rgb).convert("L"))[part]))


def _missing_share(mask: np.ndarray, valid: np.ndarray) -> float:
    """Phần điểm bị mất so với vật, lấy giá trị lớn hơn của hai cách đo.

    Mất rải rác: pixel trống nằm giữa các pixel của vật trên cùng một hàng.
    Mất cả mảng: mảng trống lớn nhất trong ảnh, vì nó có thể che một đầu vật
    hoặc một vật lạ mà cách đầu không thấy.
    """
    span = part_region(mask)
    scattered = (span & ~valid).sum() / span.sum()
    # Không bỏ đốm lẻ thì một khay lấm tấm sẽ nối thành một mảng lớn.
    lost = np.argwhere(_without_specks(~valid))
    if not len(lost):
        return float(scattered)
    largest = np.bincount(_regions(lost)).max()
    return float(max(scattered, largest / mask.sum()))


def input_problem(scene: Scene, limits: Limits = Limits()) -> str | None:
    """Lý do không thể đo, hoặc None nếu đầu vào bình thường."""
    objects = [cluster for cluster in scene.clusters if _is_object(scene, cluster)]
    if not objects:
        return "no_part"
    if len(objects) > 1:
        return "extra_object"
    mask = scene.mask(objects[0])
    if mask[[0, -1]].any() or mask[:, [0, -1]].any():
        return "part_out_of_view"
    if _missing_share(mask, scene.valid) > limits.max_missing_share:
        return "missing_points"
    return None


def find_defects(
    heat: np.ndarray, threshold: float, pixel_mm: float
) -> list[Defect]:
    """Tách vùng vượt ngưỡng thành từng lỗi, lỗi nặng nhất trước."""
    pixels = np.argwhere(heat > threshold)
    if not len(pixels):
        return []
    labels = _regions(pixels)
    defects = []
    for label in range(labels.max() + 1):
        region = pixels[labels == label]
        values = heat[tuple(region.T)]
        row, col = region[values.argmax()]
        size = 2.0 * np.sqrt(len(region) / np.pi) * pixel_mm
        defects.append(Defect(int(row), int(col), float(values.max()), float(size)))
    return sorted(defects, key=lambda defect: defect.peak_mm, reverse=True)


def _pixel_mm(scene: Scene) -> float:
    """Khoảng cách trung vị giữa hai pixel kề nhau trên mặt nền."""
    grid = np.full((*scene.valid.shape, 2), np.nan)
    grid[scene.valid] = scene.points[:, :2]
    step = np.linalg.norm(np.diff(grid, axis=1), axis=-1)
    return float(np.nanmedian(step))


def inspect(
    xyz: np.ndarray,
    templates: list[Template],
    threshold: float,
    limits: Limits = Limits(),
) -> Inspection:
    """Kiểm tra một ảnh XYZ (mét) và trả về kết luận kèm vị trí lỗi."""
    if valid_mask(xyz).mean() < MIN_VALID_SHARE:
        return _unmeasurable("missing_points")
    scene = read_scene(xyz, limits)
    problem = input_problem(scene, limits)
    if problem is not None:
        return _unmeasurable(problem)
    heat = deviation_map(scene, templates)
    defects = find_defects(heat, threshold, _pixel_mm(scene))
    verdict = Verdict.NG if defects else Verdict.OK
    reason = "deviation" if defects else ""
    return Inspection(verdict, reason, float(heat.max()), defects, heat)
