"""Kiểm thử phần dùng chung của các script."""

import sys
from pathlib import Path

import numpy as np
import pytest
import tifffile

from scenes import make_scene
from visionqc.baseline3d import Limits
from visionqc.mvtec3d import Sample

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from evaluate_3d import choose_references, output_dir  # noqa: E402
from inspect_dataset import check_labels  # noqa: E402


def test_each_product_has_its_own_results() -> None:
    assert output_dir(Path("data/dowel"), "cpp") != output_dir(Path("data/cable_gland"), "cpp")
    assert output_dir(Path("data/dowel"), "cpp") != output_dir(Path("data/dowel"), "python")


def test_unknown_label_is_an_error() -> None:
    names = {0: "good", 255: "bent"}
    check_labels(np.array([[0, 255]], dtype=np.uint8), names, "bent/000")

    with pytest.raises(ValueError, match="bent/000.*254"):
        check_labels(np.array([[0, 254]], dtype=np.uint8), names, "bent/000")


def test_unusable_reference_is_dropped_but_still_counted(tmp_path) -> None:
    holed = make_scene()
    holed[80:120, 130:165] = 0.0
    train = []
    for stem, xyz in {"000": make_scene(), "001": holed, "002": make_scene(5)}.items():
        path = tmp_path / f"{stem}.tiff"
        tifffile.imwrite(path, xyz, photometric="rgb")
        train.append(Sample("train", "good", stem, path, path, None))

    references, held_out = choose_references(train, 3, Limits(), workers=1)

    assert [sample.stem for sample in references] == ["000", "002"]
    assert [sample.stem for sample in held_out] == ["001"]  # vẫn bị đếm là không đo được
