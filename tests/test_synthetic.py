"""Kiểm thử bộ tạo lỗi và sự cố giả."""

import numpy as np
import pytest

from scenes import make_scene
from visionqc.baseline3d import Limits, plane_frame, read_scene
from visionqc.inspection import input_problem
from visionqc.mvtec3d import valid_mask
from visionqc.synthetic import INPUT_PROBLEMS, add_defect, empty_tray, remeasure


def _height(xyz: np.ndarray) -> np.ndarray:
    points, valid = plane_frame(xyz)
    height = np.zeros(valid.shape)
    height[valid] = points[:, 2]
    return height


@pytest.mark.parametrize(("kind", "change"), [("dent", -1.0), ("bump", 1.0)])
def test_defect_moves_surface_by_depth_inside_mask_only(kind, change) -> None:
    xyz = make_scene()
    edited, mask = add_defect(xyz, kind, 4.0, 1.0, np.random.default_rng(0))

    moved = _height(edited) - _height(xyz)
    assert mask.any()
    assert moved[mask].mean() == pytest.approx(change, abs=0.05)
    assert np.abs(moved[~mask]).max() < 0.05


def test_cut_removes_material_down_to_ground() -> None:
    edited, mask = add_defect(make_scene(), "cut", 4.0, 0.0, np.random.default_rng(0))

    assert np.abs(_height(edited)[mask]).max() < 0.2


def test_defect_size_matches_requested_diameter() -> None:
    _, mask = add_defect(make_scene(), "dent", 4.0, 1.0, np.random.default_rng(3))
    rows, cols = np.nonzero(mask)

    # bước pixel 0,25 mm; lỗi có thể bị mép vật cắt bớt nên chỉ chặn trên
    assert max(np.ptp(rows), np.ptp(cols)) * 0.25 <= 4.05


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="kind"):
        add_defect(make_scene(), "scratch", 4.0, 1.0, np.random.default_rng(0))


def test_remeasure_keeps_shape_but_changes_pose() -> None:
    xyz = make_scene()
    again = remeasure(xyz, np.random.default_rng(0))

    assert not np.allclose(again, xyz, atol=1e-3)
    assert np.percentile(_height(again), 99) == pytest.approx(8.0, abs=0.2)


@pytest.mark.parametrize("reason", INPUT_PROBLEMS)
def test_each_simulated_problem_is_recognised(reason) -> None:
    xyz = INPUT_PROBLEMS[reason](make_scene(), np.random.default_rng(0))

    assert input_problem(read_scene(xyz)) == reason


def test_empty_tray_removes_every_piece_of_a_split_part() -> None:
    def wing_apart(height, u, v):
        height[(np.abs(u + 5) < 3) & (v >= 5) & (v < 8)] = 0.0
        height[(np.abs(u + 5) < 3) & (v >= 7) & (v < 10)] = 5.0

    limits = Limits(cluster_radius_mm=3.0)
    xyz = empty_tray(make_scene(edit=wing_apart), np.random.default_rng(0), limits)

    assert read_scene(xyz).clusters == []


def _ridge(height, u, v):
    """Thay khối bậc thang bằng một mái nhà dốc 45°, đỉnh cao 14 mm."""
    height[:] = np.where((np.abs(u) < 15) & (np.abs(v) < 12), 14.0 - np.abs(v), 0.0)


@pytest.mark.parametrize(("kind", "sign"), [("hollow", 1.0), ("bulge", -1.0)])
def test_hollow_and_bulge_follow_the_surface_normal(kind, sign) -> None:
    xyz = make_scene(edit=_ridge).astype(np.float64)
    for seed in range(20):  # tìm một vị trí nằm trọn trên một mái
        edited, mask = add_defect(xyz, kind, 4.0, 1.0, np.random.default_rng(seed))
        side = xyz[mask][:, 1] * 1000
        if np.all(side > 1) or np.all(side < -1):
            break
    moved = (edited - xyz)[mask] * 1000
    deepest = moved[np.linalg.norm(moved, axis=1).argmax()]

    assert np.linalg.norm(deepest) == pytest.approx(1.0, abs=0.05)
    # pháp tuyến mái dốc 45°, có tính nền nghiêng 0,1 theo x
    normal = np.array([-0.1, np.sign(side[0]) * -1.0, 1.0])
    assert deepest @ normal / np.linalg.norm(normal) * sign > 0.95


def test_hollow_fades_to_nothing_at_its_edge() -> None:
    xyz = make_scene()
    edited, mask = add_defect(xyz, "hollow", 4.0, 1.0, np.random.default_rng(0))

    moved = np.linalg.norm(edited - xyz, axis=-1) * 1000
    center = xyz[np.unravel_index(moved.argmax(), moved.shape)]
    edge = mask & (np.linalg.norm(xyz - center, axis=-1) * 1000 > 1.95)
    assert edge.any() and moved[edge].max() < 0.1
    assert moved[~mask].max() == 0


def test_lost_defect_has_no_valid_points() -> None:
    xyz = make_scene()
    edited, mask = add_defect(xyz, "lost", 4.0, 0.0, np.random.default_rng(0))

    assert mask.any() and not valid_mask(edited)[mask].any()
    np.testing.assert_array_equal(edited[~mask], xyz[~mask])
