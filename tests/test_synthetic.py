"""Kiểm thử bộ tạo lỗi và sự cố giả."""

import numpy as np
import pytest

from scenes import make_scene
from visionqc.baseline3d import Limits, plane_frame, read_scene
from visionqc.inspection import input_problem
from visionqc.mvtec3d import valid_mask
from visionqc.synthetic import (
    INPUT_PROBLEMS,
    LIGHTS,
    SURFACE_KINDS,
    add_defect,
    empty_tray,
    height_map,
    paint_defect,
    remeasure,
    shade,
)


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


@pytest.fixture(scope="module")
def surface() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Ảnh màu có vân, mask vật và tọa độ mặt nền của cảnh tổng hợp."""
    part, _, ground_xy = height_map(make_scene(), Limits())
    rows, cols = np.indices(part.shape)
    rgb = np.stack([120 + rows % 50, 110 + cols % 40, 90 + (rows + cols) % 60], axis=-1)
    return rgb.astype(np.uint8), part, ground_xy


@pytest.mark.parametrize("kind", SURFACE_KINDS)
def test_paint_changes_only_the_mask_on_the_part(surface, kind) -> None:
    rgb, part, ground_xy = surface
    before = rgb.copy()
    edited, mask = paint_defect(rgb, part, ground_xy, kind, 4.0, np.random.default_rng(0))

    assert edited.dtype == np.uint8 and mask.any() and not (mask & ~part).any()
    np.testing.assert_array_equal(edited[~mask], rgb[~mask])
    np.testing.assert_array_equal(rgb, before)
    assert (edited != rgb).any(axis=-1)[mask].mean() > 0.8  # vết phải thật sự đổi màu


@pytest.mark.parametrize("kind", ["stain", "patch", "rough"])
def test_round_paint_has_the_requested_diameter(surface, kind) -> None:
    for seed in range(50):
        _, mask = paint_defect(*surface, kind, 4.0, np.random.default_rng(seed))
        # đường kính tương đương; phần nhìn thấy luôn từ một nửa diện tích trở lên
        assert 2.8 <= 2 * np.sqrt(mask.sum() / np.pi) * 0.25 <= 4.4


def test_scratch_is_long_and_thin(surface) -> None:
    for seed in range(50):
        _, mask = paint_defect(*surface, "scratch", 10.0, np.random.default_rng(seed))
        points = surface[2][mask]
        longest = np.linalg.norm(points[:, None] - points[None], axis=-1).max()
        assert 5.0 <= longest <= 10.8
        assert 2.5 <= mask.sum() * 0.25**2 <= 7.5  # mm²


@pytest.mark.parametrize("kind", SURFACE_KINDS)
def test_same_seed_paints_the_same(surface, kind) -> None:
    first, again, other = (
        paint_defect(*surface, kind, 4.0, np.random.default_rng(seed))[0] for seed in (7, 7, 8)
    )
    np.testing.assert_array_equal(first, again)
    assert (first != other).any()


def test_patch_is_copied_from_the_donor_part_only(surface) -> None:
    rgb, part, ground_xy = surface
    donor = np.full_like(rgb, 255)  # khay trắng: không được lẫn vào mảnh dán
    donor_part = np.roll(part, 6, axis=1)
    donor[donor_part] = (10, 20, 30)
    for seed in range(20):
        edited, mask = paint_defect(
            rgb, part, ground_xy, "patch", 6.0, np.random.default_rng(seed), (donor, donor_part)
        )
        assert (edited[mask] <= rgb[mask]).all()  # pha với màu tối, không pha với khay trắng
        assert (np.abs(edited[mask].astype(int) - (10, 20, 30)).max(axis=1) <= 1).mean() > 0.3


def test_unknown_surface_kind_is_rejected(surface) -> None:
    with pytest.raises(ValueError, match="kind"):
        paint_defect(*surface, "dent", 4.0, np.random.default_rng(0))


def test_mark_that_never_fits_is_an_error(surface) -> None:
    rgb, part, ground_xy = surface
    sliver = np.zeros_like(part)
    sliver[tuple(np.argwhere(part)[:3].T)] = True
    with pytest.raises(ValueError, match="không đặt được"):
        paint_defect(rgb, sliver, ground_xy, "stain", 8.0, np.random.default_rng(0))


def _hill() -> np.ndarray:
    """Vật là một chỏm tròn thoải, đủ mọi hướng bề mặt để khớp độ sáng."""
    xyz = make_scene()
    part, _, ground_xy = height_map(xyz, Limits())
    middle = ground_xy[part].mean(axis=0)
    away = np.linalg.norm(ground_xy - middle, axis=-1)
    xyz[part, 2] += (0.02 * away[part] ** 2).astype(xyz.dtype) / 1000.0
    return xyz


def _lit(xyz: np.ndarray) -> np.ndarray:
    """Ảnh màu của bề mặt mờ, đèn chiếu xiên từ bên trái."""
    across = np.stack([np.gradient(xyz, axis=axis).astype(np.float64) for axis in (1, 0)])
    normal = np.cross(across[0], across[1])
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal *= np.where(normal[..., 2:] > 0, -1.0, 1.0)
    light = 120 + 100 * normal @ np.array([0.6, 0.0, -0.3])
    return np.repeat(np.clip(light, 0, 255)[..., None], 3, axis=2).astype(np.uint8)


@pytest.mark.parametrize("light", LIGHTS)
def test_shading_leaves_an_unchanged_surface_alone(light) -> None:
    xyz = _hill()
    rgb = _lit(xyz)

    np.testing.assert_array_equal(shade(rgb, xyz, xyz, light=light), rgb)


@pytest.mark.parametrize("kind", ["hollow", "bulge"])
def test_shading_follows_the_light(kind) -> None:
    xyz = _hill()
    rgb = _lit(xyz)
    edited, mask = add_defect(xyz, kind, 6.0, 1.0, np.random.default_rng(1))
    true = _lit(edited).astype(float)

    shaded = shade(rgb, xyz, edited)

    inside = mask & (np.abs(true - rgb).max(axis=2) > 5)  # chỗ ánh sáng thật sự đổi
    assert inside.sum() > 50
    error = np.abs(shaded.astype(float) - true)[inside].mean()
    assert error < 0.5 * np.abs(rgb.astype(float) - true)[inside].mean()


def test_shading_stays_near_the_defect() -> None:
    xyz = _hill()
    rgb = _lit(xyz)
    edited, mask = add_defect(xyz, "hollow", 4.0, 1.0, np.random.default_rng(1))

    changed = (shade(rgb, xyz, edited) != rgb).any(axis=2)

    rows, cols = np.nonzero(mask)
    near = np.zeros_like(mask)
    near[rows.min() - 4 : rows.max() + 5, cols.min() - 4 : cols.max() + 5] = True
    assert changed.any() and not (changed & ~near).any()


def test_soft_light_shows_less_and_a_glossy_surface_shows_more() -> None:
    xyz = _hill()
    rgb = _lit(xyz)
    edited, mask = add_defect(xyz, "hollow", 6.0, 1.0, np.random.default_rng(1))

    change = {
        light: shade(rgb, xyz, edited, light=light).astype(float)[mask] - rgb[mask] for light in LIGHTS
    }

    assert 0 < np.abs(change["soft"]).mean() < 0.7 * np.abs(change["fitted"]).mean()
    assert change["glossy"].max() > change["fitted"].max() + 20  # có vệt loá
