"""Kiểm thử phép đo vết lõm và cục lồi nhỏ khi có ảnh màu."""

import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from characterize_colour import (  # noqa: E402
    FAINT_MM,
    in_order,
    make_frame,
    make_images,
    plan_rounds,
    summarise,
)
from measure_speed import CELL  # noqa: E402
from scenes import make_scene  # noqa: E402
from visionqc.baseline3d import Limits  # noqa: E402
from visionqc.synthetic import LIGHTS  # noqa: E402


@pytest.fixture
def part(tmp_path) -> tuple[Path, Path]:
    noise = np.random.default_rng(0).integers(60, 200, (*make_scene().shape[:2], 3))
    paths = tmp_path / "part.tiff", tmp_path / "part.png"
    tifffile.imwrite(paths[0], make_scene(), photometric="rgb")
    Image.fromarray(noise.astype(np.uint8)).save(paths[1])
    return paths


def _read(folder: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        tifffile.imread(folder / "xyz/0007.tiff"),
        np.asarray(Image.open(folder / "unchanged/0007.png")),
        np.asarray(Image.open(folder / "fitted/0007.png")),
    )


def test_part_without_defect_is_copied_as_it_is(part, tmp_path) -> None:
    make_images(tmp_path / "out", Limits(), (7, *part, 0, None))

    xyz, unchanged, shaded = _read(tmp_path / "out")
    original = np.asarray(Image.open(part[1]))
    np.testing.assert_array_equal(xyz, make_scene())
    np.testing.assert_array_equal(unchanged, original)
    np.testing.assert_array_equal(shaded, original)


def test_defect_changes_the_shape_and_only_one_of_the_pictures(part, tmp_path) -> None:
    make_images(tmp_path / "out", Limits(), (7, *part, 0, ("hollow", 1.0, 6.0)))

    xyz, unchanged, shaded = _read(tmp_path / "out")
    assert (xyz != make_scene()).any()
    np.testing.assert_array_equal(unchanged, np.asarray(Image.open(part[1])))
    assert (shaded != unchanged).any()


def test_summary_leaves_out_parts_that_were_held_without_a_defect() -> None:
    small, large = ("hollow", 1.0, 2.0), ("dent", 1.0, 6.0)
    clean = ["OK", "OK", "REVIEW"]
    rounds = [
        [(small, "OK"), (small, "NG"), (small, "NG")],
        [(large, "REVIEW"), (small, "REVIEW"), (large, "OK")],
    ]

    result = summarise(clean, rounds)

    assert result["held_without_defect"] == [1, 3]
    assert {(s["kind"], s["diameter_mm"]): s["caught"] for s in result["shapes"]} == {
        ("hollow", 2.0): [2, 3],
        ("dent", 6.0): [1, 1],
    }
    assert result["caught"] == [3, 4]
    assert result["smooth"] == [2, 3]


def test_rounds_give_every_shape_to_half_of_the_parts() -> None:
    faint, *rounds = plan_rounds(91)

    assert {shape[1] for shape in faint} == {FAINT_MM} and len(faint) == 91
    counts = Counter(shape for shapes in rounds for shape in shapes)
    assert len(counts) == 18 and set(counts.values()) <= {45, 46}
    for part in range(91):  # một con không gặp hai lần cùng một loại lỗi
        assert len({shapes[part] for shapes in rounds}) == len(rounds) == 9


def test_frame_answers_are_put_back_in_order() -> None:
    found = [{"row": 500, "col": 900, "verdict": "NG"}, {"row": 200, "col": 500, "verdict": "OK"}]

    assert in_order(found, [(190.0, 510.0), (510.0, 850.0)]) == ["OK", "NG"]


@pytest.mark.parametrize(
    "found",
    [
        [{"row": 200, "col": 500, "verdict": "OK"}],
        [{"row": 200, "col": 500, "verdict": "OK"}, {"row": 210, "col": 520, "verdict": "NG"}],
        [{"row": 200, "col": 500, "verdict": "OK"}, {"row": 500, "col": 100, "verdict": "NG"}],
    ],
)
def test_lost_or_doubled_parts_are_an_error(found) -> None:
    with pytest.raises(ValueError, match="khung"):
        in_order(found, [(190.0, 510.0), (510.0, 850.0)])


def test_frame_holds_every_part_and_its_picture(part, tmp_path) -> None:
    items = [(*part, turns, 0, ("hollow", 1.0, 6.0) if turns == 2 else None) for turns in range(4)]

    centres = make_frame(tmp_path / "out", Limits(), 0.25, (3, items, "darker"))

    xyz = tifffile.imread(tmp_path / "out/xyz/0003.tiff")
    pictures = [np.asarray(Image.open(tmp_path / f"out/{light}/0003.png")) for light in LIGHTS]
    assert all(xyz.shape == picture.shape for picture in pictures) and len(centres) == 4
    assert xyz.shape[:2] == (2 * CELL, 3 * CELL)
    differ = (pictures[0] != pictures[1]).any(axis=2)  # chỉ con thứ ba có lỗi
    assert differ[:CELL, 2 * CELL :].any() and not differ[:CELL, : 2 * CELL].any()
    assert not differ[CELL:].any()
