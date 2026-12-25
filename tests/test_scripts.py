"""Kiểm thử phần dùng chung của các script."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

from scenes import make_scene
from visionqc.baseline3d import Limits
from visionqc.mvtec3d import Sample

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import evaluate_3d  # noqa: E402
from characterize_3d import unseen_parts  # noqa: E402
from evaluate_3d import choose_references, output_dir, split_held_out  # noqa: E402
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


def test_skip_test_never_reads_the_test_split(tmp_path, monkeypatch) -> None:
    root = tmp_path / "part"  # không có thư mục test
    for split, angles in {"train": (0, 5), "validation": (2, 3)}.items():
        for name in ("rgb", "xyz"):
            (root / split / "good" / name).mkdir(parents=True)
        for i, angle in enumerate(angles):
            folder = root / split / "good"
            tifffile.imwrite(folder / f"xyz/{i:03}.tiff", make_scene(angle), photometric="rgb")
            Image.new("RGB", (200, 200)).save(folder / f"rgb/{i:03}.png")
    out = tmp_path / "out"
    options = ["--root", str(root), "--engine", "python", "--out-dir", str(out), "--workers", "1"]
    monkeypatch.setattr(sys, "argv", ["evaluate_3d.py", *options, "--skip-test"])

    evaluate_3d.main()

    metrics = json.loads((out / "metrics.json").read_text())
    assert list(metrics) == ["threshold_mm"] and metrics["threshold_mm"] > 0


def test_unseen_parts_are_late_and_never_references() -> None:
    train = [Sample("train", "good", f"{i:03}", Path(), Path(), None) for i in range(200)]
    references, _ = evaluate_3d.split_train(train, 48)

    parts = unseen_parts(train, 48)

    assert parts and all(int(part.stem) >= 120 for part in parts)
    assert not set(parts) & set(references)


def test_good_parts_are_split_three_to_two() -> None:
    parts = [Sample("train", "good", f"{i:03}", Path(), Path(), None) for i in range(175)]

    learn, tune = split_held_out(parts)

    assert (len(learn), len(tune)) == (105, 70)
    assert not set(learn) & set(tune) and set(learn) | set(tune) == set(parts)
    assert split_held_out(parts[::-1]) == (learn, tune)  # thứ tự đầu vào không ảnh hưởng
