"""Kiểm thử kết luận OK / NG / không đo được."""

import numpy as np
import pytest

from scenes import SIZE, make_scene
from visionqc.baseline3d import Limits, make_template
from visionqc.inspection import (
    Verdict,
    brightness,
    find_defects,
    inspect,
    network_tile,
    part_region,
    repair_dead_pixels,
    surface_score,
)

THRESHOLD = 0.5


@pytest.fixture(scope="module")
def templates():
    return [make_template(make_scene(angle)) for angle in (0, 5)]


def test_find_defects_separates_regions_and_sorts_by_peak() -> None:
    heat = np.zeros((50, 50))
    heat[5:9, 5:9] = 1.0
    heat[30:40, 30:40] = 2.0
    heat[35, 36] = 3.0

    defects = find_defects(heat, THRESHOLD, pixel_mm=0.2)

    assert [defect.peak_mm for defect in defects] == [3.0, 1.0]
    assert (defects[0].row, defects[0].col) == (35, 36)
    # 100 pixel ↔ đường kính tương đương 11,28 pixel
    assert defects[0].size_mm == pytest.approx(11.28 * 0.2, abs=0.01)


def test_find_defects_joins_diagonal_neighbours() -> None:
    heat = np.zeros((10, 10))
    heat[2, 2] = heat[3, 3] = 1.0

    assert len(find_defects(heat, THRESHOLD, pixel_mm=0.2)) == 1


def test_find_defects_on_clean_map_is_empty() -> None:
    assert find_defects(np.zeros((10, 10)), THRESHOLD, pixel_mm=0.2) == []


def test_good_part_is_ok(templates) -> None:
    result = inspect(make_scene(40), templates, THRESHOLD)

    assert result.verdict is Verdict.OK
    assert result.reason == ""
    assert result.score_mm < THRESHOLD
    assert result.defects == []


def test_dented_part_is_ng_with_location_and_size(templates) -> None:
    def dent(height, u, v):
        height[np.hypot(u + 8, v) < 2.5] -= 2.0

    result = inspect(make_scene(0, dent), templates, THRESHOLD)

    assert result.verdict is Verdict.NG
    defect = result.defects[0]
    assert abs(defect.col - (SIZE / 2 - 32)) < 10
    assert abs(defect.row - SIZE / 2) < 10
    assert 3.0 < defect.size_mm < 8.0


def _empty(height, u, v):
    height[:] = 0.0


def _ground_ripple_only(height, u, v):
    height[:] = np.where(np.abs(u) < 10, 2.9, 0.0)


def _foreign_block(height, u, v):
    height[(np.abs(u) < 2) & (np.abs(v - 18) < 2)] = 6.0


def _shifted_out(height, u, v):
    height[:] = np.where((u > 5) & (np.abs(v) < 5), 8.0, 0.0)


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (_empty, "no_part"),
        (_ground_ripple_only, "no_part"),
        (_foreign_block, "extra_object"),
        (_shifted_out, "part_out_of_view"),
    ],
)
def test_abnormal_scene_is_unmeasurable(templates, edit, reason) -> None:
    result = inspect(make_scene(edit=edit), templates, THRESHOLD)

    assert result.verdict is Verdict.UNMEASURABLE
    assert result.reason == reason
    assert result.score_mm is None


@pytest.mark.parametrize("lost_share", [0.4, 0.9, 1.0])
def test_lost_points_are_unmeasurable_not_ng(templates, lost_share) -> None:
    xyz = make_scene()
    xyz[np.random.default_rng(0).random(xyz.shape[:2]) < lost_share] = 0.0

    result = inspect(xyz, templates, THRESHOLD)

    assert result.verdict is Verdict.UNMEASURABLE
    assert result.reason == "missing_points"


def test_lost_patch_at_part_end_is_unmeasurable_not_ng(templates) -> None:
    xyz = make_scene()
    xyz[80:120, 130:165] = 0.0  # cảm biến mất trọn một đầu vật

    result = inspect(xyz, templates, THRESHOLD)

    assert result.verdict is Verdict.UNMEASURABLE
    assert result.reason == "missing_points"


def test_speckled_tray_is_not_a_lost_patch(templates) -> None:
    # Khay tối làm cảm biến mất điểm lấm tấm; các đốm chạm nhau không phải một mảng.
    xyz = make_scene()
    lost = np.random.default_rng(0).random(xyz.shape[:2]) < 0.4
    lost[60:140, 35:165] = False  # vật và viền quanh vật vẫn đủ điểm
    xyz[lost] = 0.0

    assert inspect(xyz, templates, THRESHOLD).verdict is Verdict.OK


def _wing_apart(height, u, v):
    height[(np.abs(u + 5) < 3) & (v >= 5) & (v < 8)] = 0.0
    height[(np.abs(u + 5) < 3) & (v >= 7) & (v < 10)] = 5.0  # khe 2 mm


def test_limits_belong_to_the_product(templates) -> None:
    split = make_scene(edit=_wing_apart)
    holed = make_scene()
    holed[92:108, 55:75] = 0.0
    loose = Limits(cluster_radius_mm=3.0, max_missing_share=0.5)

    assert inspect(split, templates, THRESHOLD).reason == "extra_object"
    assert inspect(holed, templates, THRESHOLD).reason == "missing_points"
    assert inspect(split, templates, THRESHOLD, loose).score_mm is not None
    assert inspect(holed, templates, THRESHOLD, loose).score_mm is not None


def _ripple_beside_part(height, u, v):
    height[(np.abs(u) < 10) & (v > -9) & (v <= -5)] = 3.0


def test_tray_ripple_beside_the_part_is_not_part_of_it(templates) -> None:
    xyz = make_scene(edit=_ripple_beside_part)

    assert inspect(xyz, templates, THRESHOLD).verdict is Verdict.NG
    assert inspect(xyz, templates, THRESHOLD, Limits(min_height_mm=3.5)).verdict is Verdict.OK


def test_few_flying_points_do_not_block_inspection(templates) -> None:
    xyz = make_scene()
    xyz[20:23, 20:23, 2] -= 0.025  # 9 pixel bay cao 25 mm, có thật trong dữ liệu

    assert inspect(xyz, templates, THRESHOLD).verdict is Verdict.OK


def test_hole_without_returned_points_is_ng(templates) -> None:
    # Lỗ thủng làm cảm biến không trả về điểm nào: thiếu điểm cũng là thiếu vật liệu.
    xyz = make_scene()
    row, col = np.mgrid[:200, :200]
    xyz[np.hypot(row - 100, col - 100) < 12] = 0.0  # Ø 6 mm giữa vật

    result = inspect(xyz, templates, THRESHOLD, Limits(max_missing_share=0.35))

    assert result.verdict is Verdict.NG
    peak = result.defects[0]
    assert np.hypot(peak.row - 100, peak.col - 100) <= 10


def test_part_region_covers_lost_points_inside_the_part() -> None:
    part = np.zeros((6, 10), dtype=bool)
    part[2, [3, 4, 7]] = True  # hàng 2 mất điểm ở cột 5 và 6
    part[4, 5] = True

    expected = np.zeros_like(part)
    expected[2, 3:8] = True
    expected[4, 5] = True
    np.testing.assert_array_equal(part_region(part), expected)


def test_surface_score_ignores_marks_off_the_part() -> None:
    probability, region = np.zeros((40, 40)), np.zeros((40, 40), dtype=bool)
    region[10:30, 10:30] = True
    probability[0:5, 0:5] = 1.0

    assert surface_score(probability, region) == 0.0


def test_surface_score_averages_the_25_most_suspicious_pixels() -> None:
    probability, region = np.zeros((40, 40)), np.ones((40, 40), dtype=bool)
    probability[20, 20] = 1.0
    assert surface_score(probability, region) == pytest.approx(1 / 25)

    probability[:] = 1.0
    assert surface_score(probability, region) == pytest.approx(1.0)


def test_brightness_is_the_median_grey_on_the_part_only() -> None:
    rgb, part = np.full((20, 20, 3), 255, np.uint8), np.zeros((20, 20), dtype=bool)
    part[5:15, 5:15] = True
    rgb[part] = (200, 100, 50)
    rgb[5, 5:15] = 255  # một hàng lóa sáng không kéo lệch trung vị

    assert brightness(rgb, part) == pytest.approx(0.299 * 200 + 0.587 * 100 + 0.114 * 50, abs=1)


def test_repair_replaces_lone_pixels_and_nothing_else() -> None:
    image = np.full((40, 40, 3), 120, np.uint8)
    image[20:30, 20:30] = 200  # cạnh sắc nét thật
    image[:, 5] = (255, 0, 0)  # vết xước rộng một pixel
    clean = image.copy()
    image[10, 12] = image[0, 0] = 255
    image[24, 24] = 0
    image[30, 12] = image[31, 13] = 255  # hai điểm chết sát nhau

    np.testing.assert_array_equal(repair_dead_pixels(image), clean)
    np.testing.assert_array_equal(repair_dead_pixels(clean), clean)


def test_thin_line_scores_as_high_as_a_blob() -> None:
    region = np.ones((40, 40), dtype=bool)
    line, blob = np.zeros((40, 40)), np.zeros((40, 40))
    line[20, 5:30] = 1.0
    blob[18:23, 18:23] = 1.0

    assert surface_score(line, region) == surface_score(blob, region) == 1.0


def test_surface_score_works_on_a_region_smaller_than_the_window() -> None:
    region = np.zeros((40, 40), dtype=bool)
    region[0, :10] = True

    assert surface_score(np.ones((40, 40)), region) == pytest.approx(10 / 25)


@pytest.mark.parametrize(
    "box, expected",
    [
        ((100, 160, 90, 170), (50, 50)),  # vật ở giữa ô
        ((10, 60, 230, 295), (0, 140)),  # ô không được ra ngoài ảnh
        ((100, 221, 90, 100), (80, 15)),  # cạnh 121 + lề 2 × 8 = 137: ô 160 vẫn đủ
    ],
)
def test_network_sees_a_square_around_the_part(box, expected) -> None:
    top, bottom, left, right = box
    mask = np.zeros((300, 300), dtype=bool)
    mask[top:bottom, left:right] = True

    rows, cols = network_tile(mask, 160)

    assert (rows.start, cols.start) == expected
    assert rows.stop - rows.start == cols.stop - cols.start == 160
    assert mask[rows, cols].sum() == mask.sum()


@pytest.mark.parametrize("length, whole", [(144, False), (145, True)])
def test_part_too_long_for_the_square_is_seen_in_the_whole_image(length, whole) -> None:
    """Cắt mất một đầu của vật thì mạng không thấy lỗi ở đó mà vẫn báo tốt."""
    mask = np.zeros((300, 200), dtype=bool)
    mask[50 : 50 + length, 60:80] = True

    seen = np.ones(mask.shape)[network_tile(mask, 160)]

    assert seen.shape == ((300, 200) if whole else (160, 160))


def test_square_larger_than_the_image_is_the_whole_image() -> None:
    mask = np.zeros((96, 96), dtype=bool)
    mask[20:40, 20:40] = True

    assert np.ones(mask.shape)[network_tile(mask, 256)].shape == (96, 96)
