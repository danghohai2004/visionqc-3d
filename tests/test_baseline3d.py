"""Kiểm thử baseline 3D trên vật thể tổng hợp (khối bậc thang trên mặt nền nghiêng)."""

import numpy as np
import pytest

from visionqc.baseline3d import anomaly_map, make_template, object_mask, plane_frame

PITCH = 0.25  # mm/pixel
SIZE = 200


def _scene(angle_deg: float = 0.0, edit=None) -> np.ndarray:
    """Ảnh XYZ (mét): khối 30×10 mm bất đối xứng, camera nhìn theo +z."""
    axis = (np.arange(SIZE) - SIZE / 2) * PITCH
    x, y = np.meshgrid(axis, axis)
    a = np.radians(angle_deg)
    u, v = np.cos(a) * x + np.sin(a) * y, -np.sin(a) * x + np.cos(a) * y
    height = np.where((np.abs(u) < 15) & (np.abs(v) < 5), 8.0, 0.0)
    height[(np.abs(u - 10) < 5) & (np.abs(v) < 5)] = 5.0  # bậc thấp ở một đầu
    height[(np.abs(u + 5) < 3) & (v >= 5) & (v < 8)] = 4.0  # cánh ở một bên
    if edit is not None:
        edit(height, u, v)
    z = 500.0 + 0.1 * x - height
    return (np.stack([x, y, z], axis=-1) / 1000.0).astype(np.float32)


@pytest.fixture(scope="module")
def templates():
    return [make_template(_scene(angle)) for angle in (0, 5)]


def test_plane_frame_measures_height_above_tilted_ground() -> None:
    points, mask = plane_frame(_scene())

    assert mask.all()
    height = points[:, 2].reshape(SIZE, SIZE)
    assert abs(np.median(height[:20])) < 0.1
    assert height[SIZE // 2, SIZE // 2] == pytest.approx(8.0, abs=0.1)


def test_plane_frame_is_repeatable_on_noisy_ground() -> None:
    noise = np.random.default_rng(0).normal(0, 3e-4, (SIZE, SIZE))
    xyz = _scene()
    xyz[..., 2] += noise

    first = plane_frame(xyz)[0]
    for _ in range(10):
        np.testing.assert_array_equal(plane_frame(xyz)[0], first)


def test_object_mask_ignores_small_separate_blob() -> None:
    def add_blob(height, u, v):
        height[(np.abs(u - 20) < 1) & (np.abs(v - 20) < 1)] = 5.0

    mask = object_mask(_scene(edit=add_blob))

    assert mask[SIZE // 2, SIZE // 2]
    assert not mask[SIZE // 2 + 80, SIZE // 2 + 80]


def test_object_mask_raises_when_nothing_on_ground() -> None:
    def remove_all(height, u, v):
        height[:] = 0.0

    with pytest.raises(ValueError, match="vật thể"):
        object_mask(_scene(edit=remove_all))


@pytest.mark.parametrize("angle", [40, 175, 290])
def test_good_part_scores_low_at_any_rotation(templates, angle) -> None:
    assert anomaly_map(_scene(angle), templates).max() < 0.4


def _dent(height, u, v):
    height[(np.hypot(u + 8, v)) < 2.5] -= 2.0


def _missing_fin(height, u, v):
    height[(v >= 5)] = 0.0


@pytest.mark.parametrize(
    ("edit", "center"), [(_dent, (-8.0, 0.0)), (_missing_fin, (-5.0, 6.5))]
)
def test_defect_is_detected_and_localized(templates, edit, center) -> None:
    angle = 175
    heat = anomaly_map(_scene(angle, edit), templates)

    a = np.radians(angle)
    x = np.cos(a) * center[0] - np.sin(a) * center[1]
    y = np.sin(a) * center[0] + np.cos(a) * center[1]
    row, col = np.unravel_index(heat.argmax(), heat.shape)
    peak = ((col - SIZE / 2) * PITCH, (row - SIZE / 2) * PITCH)
    assert heat.max() > 0.8
    assert np.hypot(peak[0] - x, peak[1] - y) < 4.0


def test_anomaly_map_requires_templates() -> None:
    with pytest.raises(ValueError, match="mẫu"):
        anomaly_map(_scene(), [])
