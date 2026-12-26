"""Kiểm thử việc ghép khung nhiều sản phẩm và chạy chương trình trên khung đó."""

import csv
import subprocess

import numpy as np
import pytest
import tifffile

from scenes import PITCH, make_scene
from visionqc import cpp_engine
from visionqc.baseline3d import read_scene
from visionqc.frames import compose_frame, paint_frame, pixel_pitch, turn_part
from visionqc.mvtec3d import valid_mask

THRESHOLD = 0.5
CELL = 190


def _dent(height, u, v):
    height[np.hypot(u + 8, v) < 2.5] -= 2.0


@pytest.mark.parametrize("turns", [0, 1, 2, 3])
def test_turned_part_is_the_same_part_in_another_pose(turns) -> None:
    xyz = make_scene(20)
    turned = turn_part(xyz, turns)

    np.testing.assert_array_equal(turned[..., 2], np.rot90(xyz[..., 2], turns))
    # x vẫn tăng theo cột, y vẫn tăng theo hàng, nên đây là phép xoay chứ không phải lật
    assert np.diff(turned[..., 0], axis=1).mean() * 1000 == pytest.approx(PITCH, abs=1e-3)
    assert np.diff(turned[..., 1], axis=0).mean() * 1000 == pytest.approx(PITCH, abs=1e-3)


def test_part_pixels_do_not_depend_on_the_other_parts() -> None:
    """Một camera chỉ có một cỡ pixel, dù con đầu tiên trong khung là con nào."""
    first, second = make_scene(0), make_scene(20)
    first[..., :2] *= 1.01  # ảnh của con đầu tiên có bước pixel khác
    pitch = pixel_pitch(second)

    frame, centres = compose_frame([first, second], (1, 2), CELL, [0, 0], pitch=pitch)
    alone, [centre] = compose_frame([second], (1, 1), CELL, [0], pitch=pitch)

    def heights(xyz, where):
        row, col = np.round(where).astype(int)
        return xyz[row - 60 : row + 60, col - 60 : col + 60, 2]

    np.testing.assert_allclose(heights(frame, centres[1]), heights(alone, centre), atol=5e-4)


def test_lost_points_stay_lost_after_turning() -> None:
    xyz = make_scene()
    xyz[90:95, 60:70] = 0.0

    np.testing.assert_array_equal(valid_mask(turn_part(xyz, 1)), np.rot90(valid_mask(xyz)))


def test_composed_frame_holds_every_part_where_it_says() -> None:
    parts = [make_scene(angle) for angle in (0, 30, 60, 90, 120)]

    frame, centres = compose_frame(parts, (2, 3), CELL, [0, 1, 2, 3, 0])

    assert frame.shape == (2 * CELL, 3 * CELL, 3) and len(centres) == 5
    scene = read_scene(frame)
    found = [np.argwhere(scene.mask(cluster)).mean(axis=0) for cluster in scene.clusters]
    assert len(found) == 5
    for centre in centres:
        assert min(np.linalg.norm(centre - other) for other in found) < 1.0


def test_colours_land_on_the_same_part_as_the_points() -> None:
    parts = [make_scene(angle) for angle in (0, 30, 60)]
    colours = []
    for i, xyz in enumerate(parts):
        scene = read_scene(xyz)
        image = np.full((*xyz.shape[:2], 3), 9, np.uint8)
        image[scene.mask(scene.clusters[0])] = 100 + i
        colours.append(image)
    layout = ((1, 3), CELL, [0, 1, 2])

    frame, centres = compose_frame(parts, *layout)
    painted = paint_frame(parts, colours, *layout)

    assert painted.shape == frame.shape and painted.dtype == np.uint8
    scene = read_scene(frame)
    for cluster in scene.clusters:
        mask = scene.mask(cluster)
        i = np.argmin([np.linalg.norm(np.argwhere(mask).mean(axis=0) - c) for c in centres])
        assert (painted[mask] == 100 + i).mean() > 0.9  # riêng mép vật (khoảng 5%) pha màu với khay
    assert (painted[~np.any([scene.mask(c) for c in scene.clusters], axis=0)] == 9).mean() > 0.99


def test_colours_are_blended_not_stepped() -> None:
    """Lấy điểm ảnh gần nhất làm mép vật bị răng cưa, và mạng coi răng cưa là lỗi bề mặt."""
    xyz = make_scene()
    xyz[..., :2] *= 1.03  # cỡ pixel của máy quét khác của khung, nên phải lấy lại điểm ảnh
    ramp = np.clip(3.0 * (np.arange(200) - 60), 0, 240)
    colour = np.repeat(np.tile(ramp, (200, 1))[..., None], 3, axis=2).astype(np.uint8)

    painted = paint_frame([xyz], [colour], (1, 1), CELL, [0], pitch=PITCH)

    middle = painted[CELL // 2, CELL // 2 - 30 : CELL // 2 + 30, 0].astype(int)
    steps = np.diff(middle)
    assert steps.min() >= 2 and steps.max() <= 4  # mỗi pixel sáng thêm gần 3 mức, không 0 hay 6


def test_whole_frame_shares_one_pixel_grid() -> None:
    """Máy quét thật có bước hàng, bước cột lệch nhau và hơi xiên; xoay 90° thì đổi vai.

    Trong khung ghép, mọi chỗ trên khay phải theo cùng một lưới như ảnh của một camera.
    """
    xyz = make_scene(20)
    xyz[..., 0] = xyz[..., 0] * 1.01 - 0.02 * xyz[..., 1]

    frame, _ = compose_frame([xyz, xyz], (1, 2), CELL, [0, 1])

    scene = read_scene(frame)
    tray = scene.points[:, 2] < 1.0
    pixels = np.argwhere(scene.valid)[tray]
    design = np.column_stack([pixels, np.ones(len(pixels))])
    fit, *_ = np.linalg.lstsq(design, scene.points[tray][:, :2], rcond=None)
    error = np.linalg.norm(scene.points[tray][:, :2] - design @ fit, axis=1)
    assert error.max() < PITCH  # lệch chưa tới một pixel


@pytest.mark.parametrize(("gap", "clusters"), [(0, 1), (40, 2)])
def test_gap_is_the_space_between_the_first_two(gap, clusters) -> None:
    frame, centres = compose_frame([make_scene(0), make_scene(0)], (1, 2), CELL, [0, 0], gap)

    assert len(read_scene(frame).clusters) == clusters
    # khối dài 30 mm = 119 pixel nằm ngang, nên hai tâm cách nhau 119 + khe
    assert centres[1][1] - centres[0][1] == pytest.approx(30 / PITCH + gap, abs=2)


def test_overlapping_parts_keep_the_higher_surface() -> None:
    frame, _ = compose_frame([make_scene(0), make_scene(0)], (1, 2), CELL, [0, 0], -40)
    scene = read_scene(frame)

    assert len(scene.clusters) == 1
    raised = scene.points[scene.clusters[0], 2]
    assert np.percentile(raised, 99) == pytest.approx(8.0, abs=0.2)  # không cộng dồn


needs_program = pytest.mark.skipif(
    not cpp_engine.BINARY.exists(), reason="chưa build chương trình C++ (xem README)"
)


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    out = tmp_path_factory.mktemp("frames")
    images = {
        "ref0": make_scene(0),
        "ref5": make_scene(5),
        "alone": make_scene(20),
        "empty": make_scene(0, lambda height, u, v: height.fill(0.0)),
        "frame": compose_frame(
            [make_scene(20), make_scene(0, _dent), make_scene(50)], (1, 3), CELL, [0, 0, 1]
        )[0],
    }
    for name, xyz in images.items():
        tifffile.imwrite(out / f"{name}.tiff", xyz, photometric="rgb")
    cpp_engine.build_model(
        out / "model.yml.gz", [out / "ref0.tiff", out / "ref5.tiff"], 7, threshold=THRESHOLD
    )
    return out


def _run(folder, *extra, name="frame") -> int:
    command = [cpp_engine.BINARY, "inspect", "--model", folder / "model.yml.gz"]
    return subprocess.run(
        [*command, *extra, folder / f"{name}.tiff"], capture_output=True
    ).returncode


@needs_program
def test_single_part_mode_still_refuses_two_parts(folder, tmp_path) -> None:
    log = tmp_path / "log.csv"

    assert _run(folder, "--log", log) == 3
    [row] = csv.DictReader(log.open(encoding="utf-8"))
    assert (row["reason"], row["part"], row["row"], row["col"]) == ("extra_object", "", "", "")


@needs_program
def test_multi_writes_one_row_per_part(folder, tmp_path) -> None:
    log = tmp_path / "log.csv"

    assert _run(folder, "--multi", "--log", log, "--heatmap-dir", tmp_path) == 2
    assert _run(folder, "--multi", "--log", log, name="empty") == 3

    *parts, empty = csv.DictReader(log.open(encoding="utf-8"))
    assert [(r["part"], r["verdict"]) for r in parts] == [("1", "OK"), ("2", "NG"), ("3", "OK")]
    assert len({r["heatmap"] for r in parts}) == 1  # một ảnh cho cả khung
    assert (empty["verdict"], empty["reason"], empty["part"]) == ("UNMEASURABLE", "no_part", "")
    assert sorted(path.name for path in tmp_path.glob("frame*")) == ["frame.png", "frame.tiff"]


@needs_program
def test_python_reads_each_part_with_its_position(folder) -> None:
    _, centres = compose_frame(
        [make_scene(20), make_scene(0, _dent), make_scene(50)], (1, 3), CELL, [0, 0, 1]
    )
    paths = [folder / f"{name}.tiff" for name in ("frame", "empty", "frame", "frame")]

    frames = cpp_engine.inspect_frames(paths, folder / "model.yml.gz", THRESHOLD, workers=2)

    assert [len(parts) for parts in frames] == [3, 1, 3, 3]
    assert (frames[1][0]["reason"], frames[1][0]["row"]) == ("no_part", None)
    for parts in (frames[0], frames[3]):
        assert [part["verdict"] for part in parts] == ["OK", "NG", "OK"]
        for part, centre in zip(parts, centres):
            assert np.hypot(part["row"] - centre[0], part["col"] - centre[1]) < 2
    [defect] = frames[0][1]["defects"]
    assert abs(defect["col"] - (centres[1][1] - 32)) < 20  # theo pixel của cả khung


@needs_program
def test_composed_part_scores_like_the_original(folder) -> None:
    [alone] = cpp_engine.inspect_files(
        [folder / "alone.tiff"], folder / "model.yml.gz", THRESHOLD, 1
    )
    [parts] = cpp_engine.inspect_frames(
        [folder / "frame.tiff"], folder / "model.yml.gz", THRESHOLD, 1
    )

    assert parts[0]["score"] == pytest.approx(alone["score"], abs=0.02)
