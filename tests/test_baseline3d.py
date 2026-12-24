"""Kiểm thử baseline 3D trên vật thể tổng hợp (khối bậc thang trên mặt nền nghiêng)."""

import numpy as np
import pytest

from scenes import PITCH, SIZE, make_scene
from visionqc.baseline3d import (
    Template,
    _split_missing,
    anomaly_map,
    make_template,
    object_mask,
    plane_frame,
    read_scene,
)


@pytest.fixture(scope="module")
def templates():
    return [make_template(make_scene(angle)) for angle in (0, 5)]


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


def test_object_mask_ignores_small_separate_blob() -> None:
    def add_blob(height, u, v):
        height[(np.abs(u - 20) < 1) & (np.abs(v - 20) < 1)] = 5.0

    mask = object_mask(make_scene(edit=add_blob))

    assert mask[SIZE // 2, SIZE // 2]
    assert not mask[SIZE // 2 + 80, SIZE // 2 + 80]


def test_read_scene_lists_clusters_largest_first() -> None:
    def add_blob(height, u, v):
        height[(np.abs(u - 20) < 1) & (np.abs(v - 20) < 1)] = 5.0

    scene = read_scene(make_scene(edit=add_blob))

    assert len(scene.clusters) == 2
    assert len(scene.clusters[0]) > len(scene.clusters[1])
    assert scene.mask(scene.clusters[1])[SIZE // 2 + 80, SIZE // 2 + 80]


def test_read_scene_of_empty_tray_has_no_clusters() -> None:
    def remove_all(height, u, v):
        height[:] = 0.0

    assert read_scene(make_scene(edit=remove_all)).clusters == []


def test_object_mask_raises_when_nothing_on_ground() -> None:
    def remove_all(height, u, v):
        height[:] = 0.0

    with pytest.raises(ValueError, match="vật thể"):
        object_mask(make_scene(edit=remove_all))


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


def test_anomaly_map_requires_templates() -> None:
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
    seen_more = [Template(np.vstack([t.fine, under]), t.coarse) for t in templates]

    scene = make_scene()
    np.testing.assert_allclose(
        anomaly_map(scene, seen_more), anomaly_map(scene, templates), atol=0.02
    )


def test_map_is_finite_with_empty_pixels(templates) -> None:
    xyz = make_scene()
    xyz[95:105, 95:105] = 0.0

    assert np.isfinite(anomaly_map(xyz, templates)).all()
