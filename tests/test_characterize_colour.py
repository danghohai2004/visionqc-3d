"""Kiểm thử phép đo vết lõm và cục lồi nhỏ khi có ảnh màu."""

import sys
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from characterize_colour import SHAPES, make_images, summarise  # noqa: E402
from scenes import make_scene  # noqa: E402
from visionqc.baseline3d import Limits  # noqa: E402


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
        np.asarray(Image.open(folder / "shaded/0007.png")),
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
    clean = ["OK", "OK", "REVIEW"]
    caught = {shape: ["OK", "REVIEW", "NG"] for shape in SHAPES}

    result = summarise(clean, caught)

    assert result["held_without_defect"] == 1
    assert all(row["caught"] == [1, 2] for row in result["shapes"])
    assert result["caught"] == [len(SHAPES), 2 * len(SHAPES)]
    assert result["smooth"] == [8, 16]  # chỏm cầu lõm và lồi, bốn cỡ
