"""Kiểm thử baseline 3D trên vật thể tổng hợp (khối bậc thang trên mặt nền nghiêng)."""

import numpy as np
import pytest

from scenes import PITCH, SIZE, make_scene
from visionqc.baseline3d import (
    ALIGN_EVERY,
    FINE_VOXEL,
    NearestTable,
    Template,
    _alignment_points,
    _downsample,
    _icp,
    _split_missing,
    _transform,
    deviation_map,
    make_template,
    plane_frame,
    read_scene,
)


@pytest.fixture(scope="module")
def templates():
    return [make_template(make_scene(angle)) for angle in (0, 5)]


def anomaly_map(xyz, templates):
    return deviation_map(read_scene(xyz), templates)


def test_plane_frame_measures_height_above_tilted_ground() -> None:
    points, mask = plane_frame(make_scene())

    assert mask.all()
    height = points[:, 2].reshape(SIZE, SIZE)
    assert abs(np.median(height[:20])) < 0.1
    assert height[SIZE // 2, SIZE // 2] == pytest.approx(8.0, abs=0.1)


def test_tall_part_does_not_lift_the_ground() -> None:
    def tall(height, u, v):
        height[(np.abs(u) < 11) & (np.abs(v + 4) < 11)] = 40.0

    points, _ = plane_frame(make_scene(edit=tall))

    assert abs(points[:SIZE, 2]).max() < 0.1  # hàng đầu là mặt khay
    assert points[:, 2].max() == pytest.approx(40.0, abs=0.3)


def test_plane_frame_is_repeatable_on_noisy_ground() -> None:
    noise = np.random.default_rng(0).normal(0, 3e-4, (SIZE, SIZE))
    xyz = make_scene()
    xyz[..., 2] += noise

    first = plane_frame(xyz)[0]
    for _ in range(10):
        np.testing.assert_array_equal(plane_frame(xyz)[0], first)


def test_read_scene_lists_clusters_largest_first() -> None:
    def add_blob(height, u, v):
        height[(np.abs(u - 20) < 1) & (np.abs(v - 20) < 1)] = 5.0

    scene = read_scene(make_scene(edit=add_blob))

    assert len(scene.clusters) == 2
    part = scene.mask(scene.clusters[0])
    assert part[SIZE // 2, SIZE // 2]
    assert not part[SIZE // 2 + 80, SIZE // 2 + 80]
    assert scene.mask(scene.clusters[1])[SIZE // 2 + 80, SIZE // 2 + 80]


def test_read_scene_of_empty_tray_has_no_clusters() -> None:
    def remove_all(height, u, v):
        height[:] = 0.0

    assert read_scene(make_scene(edit=remove_all)).clusters == []


def test_template_of_empty_tray_is_an_error() -> None:
    def remove_all(height, u, v):
        height[:] = 0.0

    with pytest.raises(ValueError, match="vật thể"):
        make_template(make_scene(edit=remove_all))


@pytest.mark.parametrize("angle", [40, 175, 290])
def test_good_part_scores_low_at_any_rotation(templates, angle) -> None:
    assert anomaly_map(make_scene(angle), templates).max() < 0.4


def _dent(height, u, v):
    height[(np.hypot(u + 8, v)) < 2.5] -= 2.0


def _missing_fin(height, u, v):
    height[(v >= 5)] = 0.0


@pytest.mark.parametrize(
    ("edit", "center"), [(_dent, (-8.0, 0.0)), (_missing_fin, (-5.0, 6.5))]
)
def test_defect_is_detected_and_localized(templates, edit, center) -> None:
    angle = 175
    heat = anomaly_map(make_scene(angle, edit), templates)

    a = np.radians(angle)
    x = np.cos(a) * center[0] - np.sin(a) * center[1]
    y = np.sin(a) * center[0] + np.cos(a) * center[1]
    row, col = np.unravel_index(heat.argmax(), heat.shape)
    peak = ((col - SIZE / 2) * PITCH, (row - SIZE / 2) * PITCH)
    assert heat.max() > 0.8
    assert np.hypot(peak[0] - x, peak[1] - y) < 4.0


def test_table_lookup_agrees_with_the_cpp_rule() -> None:
    """Hai điểm trên trục x, ô 0,5 mm, gốc lưới ở −1: tính tay được từng ô."""
    table = NearestTable.build(np.array([[0.0, 0, 0], [0.6, 0, 0]]), cell=0.5, reach=1.0)
    x = [0.24, 0.31, -0.99, -1.0, 1.59, 1.61, 9.0, np.nan]
    queries = np.column_stack([x, np.zeros((len(x), 2))])

    index, squared = table.nearest(queries, 1.0)

    assert table.cells.shape == (6, 5, 5)
    assert table.cells[2, 2, 2] == 0  # ô chứa 0,31 nhớ điểm 0, bước đi mới ra điểm 1
    assert index.tolist() == [0, 1, 0, -1, 1, -1, -1, -1]  # đúng bằng giới hạn là quá xa
    assert squared[:3] == pytest.approx([0.24**2, 0.29**2, 0.99**2])
    assert np.isinf(squared[index < 0]).all()


def test_table_almost_always_finds_the_nearest_point() -> None:
    cloud = make_template(make_scene()).fine
    table = NearestTable.build(cloud, cell=0.5, reach=1.0)
    queries = cloud + np.random.default_rng(0).uniform(-0.4, 0.4, cloud.shape)
    exact = np.square(queries[:, None] - cloud).sum(axis=2).min(axis=1)

    index, squared = table.nearest(queries, 1.0)

    assert (index >= 0).all()
    assert (squared <= exact + 1e-12).mean() > 0.98


def test_icp_recovers_a_known_motion() -> None:
    cloud = make_template(make_scene()).fine
    angle, motion = 0.01, np.eye(4)
    motion[:2, :2] = [[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]]
    motion[:3, 3] = [0.03, -0.02, 0.02]
    source = _transform(np.linalg.inv(motion), cloud)

    found = _icp(source, NearestTable.build(cloud, 0.5, 1.0), 1.0, np.eye(4))

    assert np.linalg.norm(_transform(found, source) - cloud, axis=1).max() < 0.01


def test_alignment_points_follow_the_cell_order() -> None:
    """Bản C++ lấy theo thứ tự ô; Open3D trả điểm theo thứ tự khác, lấy thẳng thì hai bên lệch nhau."""
    rng = np.random.default_rng(0)
    part = rng.uniform(0, [30, 10, 8], (20000, 3))

    points = _alignment_points(part)

    everything = _downsample(part, FINE_VOXEL)
    cells = np.floor((everything - part.min(axis=0)) / FINE_VOXEL + 0.5).astype(int)
    in_order = [everything[i] for i in sorted(range(len(cells)), key=lambda i: tuple(cells[i]))]
    np.testing.assert_array_equal(points, in_order[::ALIGN_EVERY])
    np.testing.assert_allclose(_alignment_points(rng.permutation(part)), points, atol=1e-9)


def test_deviation_map_requires_templates() -> None:
    with pytest.raises(ValueError, match="mẫu"):
        anomaly_map(make_scene(), [])


def test_hidden_point_is_not_missing_material() -> None:
    distance = np.full(4, 0.5)
    gap = np.array([0.0, -2.0, 0.3, np.nan])  # vừa khít, bị che, thấp đi, pixel trống

    cut, lost = _split_missing(distance, gap)

    np.testing.assert_allclose(cut, [0, 0, 0.3, 0])
    np.testing.assert_allclose(lost, [0, 0, 0, 0.5])


def test_part_hidden_in_this_view_is_ok(templates) -> None:
    # Ảnh quét không chứa được hai độ cao ở một pixel nên thêm thẳng vào mẫu
    # một mảng 4×4 mm nằm dưới bề mặt vật 2 mm.
    side = np.arange(-2, 2.01, 0.5)
    x, y = np.meshgrid(side, side)
    under = np.column_stack([x.ravel(), y.ravel(), np.full(x.size, 6.0)])
    seen_more = [Template.build(np.vstack([t.fine, under]), t.coarse) for t in templates]

    scene = make_scene()
    np.testing.assert_allclose(
        anomaly_map(scene, seen_more), anomaly_map(scene, templates), atol=0.02
    )


def test_map_is_finite_with_empty_pixels(templates) -> None:
    xyz = make_scene()
    xyz[95:105, 95:105] = 0.0

    assert np.isfinite(anomaly_map(xyz, templates)).all()
