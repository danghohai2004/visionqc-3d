"""Baseline 3D: tách mặt nền, so khớp vật với các mẫu tốt, đo sai lệch bề mặt.

Mọi khoảng cách bên trong module tính bằng mm.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import open3d as o3d

from visionqc.mvtec3d import valid_mask

# Các hằng số được chọn trên train/validation (kèm lỗi giả), không dùng tập test.
FINE_VOXEL, COARSE_VOXEL = 0.5, 1.5
ALIGN_EVERY = 4  # khớp tinh chỉ cần một phần tư số điểm; phép đo sau đó dùng đủ điểm
NEAREST_TEMPLATES = 20  # số mẫu gần nhất được khớp tinh; chọn trên train
MAX_DISTANCE = 3.0  # chặn trên để vài điểm nhiễu xa không chi phối điểm số
SMOOTH_PIXELS = 15
CUT_PIXELS = 9  # phần thiếu nhìn thấy được ít nhiễu hơn nên dùng cửa sổ nhỏ
SPLAT_RADIUS = 2  # lấp khe giữa các điểm mẫu (0,5 mm ~ 3 pixel)
FINE_RADIUS, COARSE_RADIUS = 1.0, 3.0  # bán kính ghép cặp ICP
FINE_CELL, COARSE_CELL = 0.5, 1.0  # ô của bảng tra điểm gần nhất
BESIDE = 8  # số điểm kề bên được xét ở mỗi bước đi trong bảng tra
ICP_ITERATIONS, ICP_TOLERANCE = 30, 1e-6


@dataclass(frozen=True)
class Limits:
    """Giới hạn đầu vào, khác nhau theo sản phẩm và đo trên mẫu tốt của chính nó.

    Vật cao tự che khuất: bóng che tách vật thành nhiều cụm và để lại mảng trống.
    """

    cluster_radius_mm: float = 1.0  # hai cụm cách nhau dưới mức này là một vật
    max_missing_share: float = 0.05  # phần điểm mất tối đa so với vật
    min_height_mm: float = 2.0  # thấp hơn mức này là gợn của khay


@dataclass(frozen=True)
class NearestTable:
    """Bảng tra điểm gần nhất, cùng quy tắc với ``NearestTable`` của bản C++.

    Mỗi ô nhớ điểm gần tâm ô nhất; từ đó đi sang điểm kề bên tới khi không còn điểm nào
    gần hơn. Chỉ dùng để khớp hình, không để đo.
    """

    points: np.ndarray  # (N, 3)
    origin: np.ndarray  # góc nhỏ nhất của lưới
    cell: float
    cells: np.ndarray  # chỉ số điểm, theo thứ tự (x, y, z)
    beside: np.ndarray  # (N, BESIDE), điểm kề bên của từng điểm

    @classmethod
    def build(cls, points: np.ndarray, cell: float, reach: float) -> NearestTable:
        """Phủ hết vùng cách đám mây tới ``reach`` mm."""
        search = o3d.core.nns.NearestNeighborSearch(o3d.core.Tensor(points))
        search.knn_index()
        origin = points.min(axis=0) - reach
        shape = (np.floor((points.max(axis=0) + reach - origin) / cell) + 1).astype(int)
        centers = origin + (np.stack(np.indices(shape), axis=-1).reshape(-1, 3) + 0.5) * cell
        cells = search.knn_search(o3d.core.Tensor(centers), 1)[0].numpy()
        # Lấy dư một điểm, vì điểm gần nhất của mỗi điểm là chính nó.
        count = min(BESIDE + 1, len(points))
        found = search.knn_search(o3d.core.Tensor(points), count)[0].numpy()
        itself = np.arange(len(points))[:, None]
        found = np.take_along_axis(found, np.argsort(found == itself, axis=1, kind="stable"), axis=1)
        beside = np.repeat(itself, BESIDE, axis=1)
        beside[:, : count - 1] = found[:, : count - 1]
        return cls(points, origin, cell, cells.reshape(shape).astype(np.int32), beside)

    def nearest(self, queries: np.ndarray, limit: float) -> tuple[np.ndarray, np.ndarray]:
        """Chỉ số và bình phương khoảng cách; không có điểm nào gần hơn ``limit`` thì −1, inf."""
        at = np.floor((queries - self.origin) / self.cell)
        inside = np.flatnonzero(((at >= 0) & (at < self.cells.shape)).all(axis=1))
        index = self.cells[tuple(at[inside].astype(int).T)]
        squared = np.square(queries[inside] - self.points[index]).sum(axis=1)
        moving = np.arange(len(inside))
        while len(moving):
            around = self.beside[index[moving]]
            gaps = np.square(queries[inside[moving], None] - self.points[around]).sum(axis=2)
            best = gaps.argmin(axis=1)[:, None]
            closest = np.take_along_axis(gaps, best, axis=1)[:, 0]
            closer = closest < squared[moving]
            moving = moving[closer]
            index[moving] = np.take_along_axis(around, best, axis=1)[closer, 0]
            squared[moving] = closest[closer]
        all_index, all_squared = np.full(len(queries), -1), np.full(len(queries), np.inf)
        near = squared < limit**2
        all_index[inside[near]], all_squared[inside[near]] = index[near], squared[near]
        return all_index, all_squared


@dataclass(frozen=True)
class Template:
    """Point cloud của một mẫu tốt, đã đưa về hệ tọa độ chuẩn."""

    fine: np.ndarray
    coarse: np.ndarray
    fine_table: NearestTable
    coarse_table: NearestTable

    @classmethod
    def build(cls, fine: np.ndarray, coarse: np.ndarray) -> Template:
        return cls(
            fine,
            coarse,
            NearestTable.build(fine, FINE_CELL, FINE_RADIUS),
            NearestTable.build(coarse, COARSE_CELL, COARSE_RADIUS),
        )


@dataclass(frozen=True)
class Scene:
    """Các điểm hợp lệ trong hệ mặt nền và những cụm điểm nhô lên khỏi nền."""

    points: np.ndarray  # (N, 3) mm, cột z là chiều cao
    valid: np.ndarray  # (H, W) bool, thứ tự điểm theo argwhere(valid)
    clusters: list[np.ndarray]  # chỉ số điểm của từng cụm, cụm lớn nhất trước

    def mask(self, index: np.ndarray) -> np.ndarray:
        """Mask (H, W) của các điểm được chọn."""
        mask = np.zeros(self.valid.shape, dtype=bool)
        mask[tuple(np.argwhere(self.valid)[index].T)] = True
        return mask


def _cloud(points: np.ndarray) -> o3d.geometry.PointCloud:
    return o3d.geometry.PointCloud(
        o3d.utility.Vector3dVector(np.asarray(points, dtype=np.float64))
    )


def _downsample(points: np.ndarray, voxel: float) -> np.ndarray:
    return np.asarray(_cloud(points).voxel_down_sample(voxel).points)


def _alignment_points(part: np.ndarray) -> np.ndarray:
    """Các điểm dùng để khớp tinh, lấy cách đều theo thứ tự ô (x, y, z) như bản C++."""
    fine = _downsample(part, FINE_VOXEL)
    cells = np.floor((fine - part.min(axis=0)) / FINE_VOXEL + 0.5)
    return fine[np.lexsort(cells.T[::-1])[::ALIGN_EVERY]]


def _transform(matrix: np.ndarray, points: np.ndarray) -> np.ndarray:
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def _distance(source: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Khoảng cách từ mỗi điểm nguồn tới điểm đích gần nhất."""
    distance = _cloud(source).compute_point_cloud_distance(_cloud(target))
    return np.minimum(np.asarray(distance), MAX_DISTANCE)


def plane_frame(xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Đổi các điểm hợp lệ sang hệ gắn với mặt nền: cột z là chiều cao (mm).

    Trả về (điểm (N, 3), mask pixel hợp lệ); thứ tự điểm theo ``xyz[mask]``.
    """
    mask = valid_mask(xyz)
    points = xyz[mask].astype(np.float64) * 1000.0
    # Nền chiếm đa số điểm nên fit lặp z = ax + by + c, loại dần điểm xa, là đủ;
    # RANSAC của Open3D chạy đa luồng, không lặp lại được dù đặt seed.
    # Đơn giản hoá: khay phải chiếm hơn nửa số điểm; nếu không thì cần RANSAC
    design = np.column_stack([points[:, :2], np.ones(len(points))])
    ground = np.ones(len(points), dtype=bool)
    # Vật cao kéo lệch lần fit đầu tới cả chục mm, nên trước tiên chỉ giữ nửa số
    # điểm gần mặt phẳng nhất, chưa dùng giới hạn tính bằng mm.
    for _ in range(5):
        coefficients = np.linalg.lstsq(design[ground], points[ground, 2], rcond=None)[0]
        residual = np.abs(points[:, 2] - design @ coefficients)
        ground = residual <= np.median(residual)
    for limit in (5.0, 2.0, 1.0, 1.0, 1.0):
        coefficients = np.linalg.lstsq(design[ground], points[ground, 2], rcond=None)[0]
        ground = np.abs(points[:, 2] - design @ coefficients) < limit
    slope_x, slope_y, intercept = coefficients
    scale = np.sqrt(slope_x**2 + slope_y**2 + 1.0)
    normal = np.array([slope_x, slope_y, -1.0]) / scale  # hướng về camera
    offset = intercept / scale
    x_axis = np.cross([0.0, 1.0, 0.0], normal)
    x_axis /= np.linalg.norm(x_axis)
    y_axis = np.cross(normal, x_axis)
    frame = np.column_stack(
        [points @ x_axis, points @ y_axis, points @ normal + offset]
    )
    return frame, mask


def read_scene(xyz: np.ndarray, limits: Limits = Limits()) -> Scene:
    """Tách mặt nền và gom các điểm nhô lên thành từng cụm."""
    points, valid = plane_frame(xyz)
    raised = np.flatnonzero(points[:, 2] > limits.min_height_mm)
    if not len(raised):
        return Scene(points, valid, [])
    # Gom cụm theo hình chiếu để thành đứng không tách vật làm đôi.
    footprint = points[raised] * [1.0, 1.0, 0.0]
    labels = np.array(_cloud(footprint).cluster_dbscan(limits.cluster_radius_mm, 8), dtype=int)
    clusters = [raised[labels == label] for label in range(labels.max() + 1)]
    return Scene(points, valid, sorted(clusters, key=len, reverse=True))


def _part_index(scene: Scene) -> np.ndarray:
    if not scene.clusters:
        raise ValueError("Không tìm thấy vật thể trên mặt nền")
    return scene.clusters[0]


def _canonical_pose(points: np.ndarray) -> np.ndarray:
    """Ma trận 4×4 đưa tâm vật về gốc và trục dài về trục x."""
    center = points[:, :2].mean(axis=0)
    axis = np.linalg.eigh(np.cov(points[:, :2].T))[1][:, 1]
    pose = np.eye(4)
    pose[:2, :2] = [[axis[0], axis[1]], [-axis[1], axis[0]]]
    pose[:2, 3] = -pose[:2, :2] @ center
    return pose


def make_template(xyz: np.ndarray, limits: Limits = Limits()) -> Template:
    """Tạo mẫu tham chiếu từ ảnh XYZ của một sản phẩm tốt."""
    scene = read_scene(xyz, limits)
    part = scene.points[_part_index(scene)]
    part = _transform(_canonical_pose(part), part)
    return Template.build(_downsample(part, FINE_VOXEL), _downsample(part, COARSE_VOXEL))


def _rigid_fit(source: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Phép quay và dịch đưa ``source`` về sát ``target`` nhất (Umeyama, không đổi cỡ)."""
    source_mean, target_mean = source.mean(axis=0), target.mean(axis=0)
    u, _, vt = np.linalg.svd((target - target_mean).T @ (source - source_mean))
    u[:, 2] *= np.sign(np.linalg.det(u) * np.linalg.det(vt))  # không cho phép lật gương
    pose = np.eye(4)
    pose[:3, :3] = u @ vt
    pose[:3, 3] = target_mean - pose[:3, :3] @ source_mean
    return pose


def _icp(
    source: np.ndarray, target: NearestTable, radius: float, initial: np.ndarray
) -> np.ndarray:
    """ICP điểm–điểm, chỉ ghép các cặp gần hơn ``radius``."""

    def match(moved: np.ndarray) -> tuple[np.ndarray, np.ndarray, float, float]:
        index, squared = target.nearest(moved, radius)
        near = index >= 0
        rmse = float(np.sqrt(squared[near].mean())) if near.any() else 0.0
        return moved[near], target.points[index[near]], near.mean(), rmse

    pose, moved = initial, _transform(initial, source)
    pairs = match(moved)
    for _ in range(ICP_ITERATIONS):
        if not len(pairs[0]):
            break
        before, update = pairs, _rigid_fit(*pairs[:2])
        pose, moved = update @ pose, _transform(update, moved)
        pairs = match(moved)
        if (
            abs(before[2] - pairs[2]) < ICP_TOLERANCE
            and abs(before[3] - pairs[3]) < ICP_TOLERANCE
        ):
            break
    return pose


def _nearest_templates(
    part: np.ndarray, templates: list[Template]
) -> list[tuple[Template, np.ndarray]]:
    """Khớp thô với mọi mẫu, trả về các mẫu giống nhất kèm phép biến đổi."""
    coarse = _downsample(part, COARSE_VOXEL)
    candidates = []
    for template in templates:
        # Trục dài không phân biệt đầu/đuôi nên thử cả hai chiều, chỉ giữ chiều
        # khớp hơn: tư thế ngược có thể che mất phần bị thiếu.
        fits = []
        for sign in (1.0, -1.0):
            pose = _icp(
                coarse, template.coarse_table, COARSE_RADIUS, np.diag([sign, sign, 1.0, 1.0])
            )
            moved = _transform(pose, coarse)
            error = (
                _distance(moved, template.coarse).mean()
                + _distance(template.coarse, moved).mean()
            )
            fits.append((error, template, pose))
        candidates.append(min(fits, key=lambda fit: fit[0]))
    candidates.sort(key=lambda candidate: candidate[0])
    return [(template, pose) for _, template, pose in candidates[:NEAREST_TEMPLATES]]


def _splat(pixels: np.ndarray, values: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Vẽ giá trị lên ảnh, mỗi điểm phủ một ô vuông nhỏ, lấy giá trị lớn nhất."""
    image = np.zeros(shape)
    base = np.round(pixels).astype(int)
    offsets = range(-SPLAT_RADIUS, SPLAT_RADIUS + 1)
    for d_row in offsets:
        for d_col in offsets:
            row, col = base[:, 0] + d_row, base[:, 1] + d_col
            inside = (row >= 0) & (row < shape[0]) & (col >= 0) & (col < shape[1])
            np.maximum.at(image, (row[inside], col[inside]), values[inside])
    return image


def box_mean(image: np.ndarray, size: int) -> np.ndarray:
    half = size // 2
    total = np.pad(image, ((half + 1, half), (half + 1, half))).cumsum(0).cumsum(1)
    window = total[size:, size:] - total[:-size, size:] - total[size:, :-size]
    # Sai số cộng dồn có thể cho giá trị âm cực nhỏ ở vùng toàn 0.
    return np.maximum(window + total[:-size, :-size], 0.0) / size**2


def _split_missing(distance: np.ndarray, gap: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Tách sai lệch mẫu → vật thành phần bị khuyết và phần cảm biến không thấy.

    ``gap`` là chiều cao điểm mẫu trừ chiều cao đo được tại pixel của nó, NaN nếu
    pixel trống. Đo được cao hơn điểm mẫu nghĩa là điểm mẫu bị che, không phải thiếu.
    """
    empty = np.isnan(gap)
    cut = np.where(empty, 0.0, np.minimum(distance, np.maximum(gap, 0.0)))
    return cut, np.where(empty, distance, 0.0)


def deviation_map(scene: Scene, templates: list[Template]) -> np.ndarray:
    """Bản đồ sai lệch (H, W) tính bằng mm; điểm số của ảnh là giá trị lớn nhất.

    Đo hai chiều: vật → mẫu bắt phần thừa/biến dạng, mẫu → vật bắt phần bị thiếu
    (xem ``_split_missing``).
    Mỗi vị trí lấy sai lệch nhỏ nhất trong các mẫu gần nhất, vì chỉ cần giống
    một mẫu tốt là đủ.
    """
    if not templates:
        raise ValueError("Cần ít nhất một mẫu tham chiếu")
    points, valid, index = scene.points, scene.valid, _part_index(scene)
    pose = _canonical_pose(points[index])
    points = _transform(pose, points)
    part = points[index]
    sparse = _alignment_points(part)

    pixels = np.argwhere(valid)
    # Đơn giản hoá: xấp xỉ affine điểm → pixel; dùng camera_parameters.json nếu vật cao
    to_pixel = np.linalg.lstsq(
        np.column_stack([points, np.ones(len(points))]), pixels, rcond=None
    )[0]

    height = np.full(valid.shape, np.nan)
    height[valid] = points[:, 2]

    extra, cuts, losses = [], [], []
    for template, initial in _nearest_templates(part, templates):
        aligned = _icp(sparse, template.fine_table, FINE_RADIUS, initial)
        moved = _transform(aligned, part)
        extra.append(_distance(moved, template.fine))
        back = _transform(np.linalg.inv(aligned), template.fine)
        projected = np.column_stack([back, np.ones(len(back))]) @ to_pixel
        row, col = np.clip(np.round(projected).astype(int), 0, np.array(valid.shape) - 1).T
        cut, lost = _split_missing(
            _distance(template.fine, moved), back[:, 2] - height[row, col]
        )
        cuts.append(_splat(projected, cut, valid.shape))
        losses.append(_splat(projected, lost, valid.shape))
    extra_map = np.zeros(valid.shape)
    extra_map[tuple(pixels[index].T)] = np.min(extra, axis=0)
    return np.maximum.reduce(
        [
            box_mean(extra_map, SMOOTH_PIXELS),
            box_mean(np.min(cuts, axis=0), CUT_PIXELS),
            box_mean(np.min(losses, axis=0), SMOOTH_PIXELS),
        ]
    )
