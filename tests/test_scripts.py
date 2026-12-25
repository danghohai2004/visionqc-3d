"""Kiểm thử phần dùng chung của các script."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import tifffile
import yaml
from PIL import Image

from scenes import make_scene
from visionqc.baseline3d import Limits
from visionqc.mvtec3d import Sample

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import evaluate_3d  # noqa: E402
from characterize_3d import caught_on_ok_parts, unseen_parts  # noqa: E402
from evaluate_3d import (  # noqa: E402
    calibrate,
    choose_references,
    output_dir,
    split_held_out,
)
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
    for split, angles in {"train": range(0, 35, 5), "validation": (2, 3)}.items():
        for name in ("rgb", "xyz"):
            (root / split / "good" / name).mkdir(parents=True)
        for i, angle in enumerate(angles):
            folder = root / split / "good"
            tifffile.imwrite(folder / f"xyz/{i:03}.tiff", make_scene(angle), photometric="rgb")
            Image.new("RGB", (200, 200)).save(folder / f"rgb/{i:03}.png")
    out = tmp_path / "out"
    config = yaml.safe_load(evaluate_3d.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    config["baseline3d"]["templates"] = 2  # năm mẫu còn lại để lấy ngưỡng
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config))
    options = ["--config", str(tmp_path / "config.yaml"), "--root", str(root), "--engine", "python", "--out-dir", str(out), "--workers", "1"]
    monkeypatch.setattr(sys, "argv", ["evaluate_3d.py", *options, "--skip-test"])

    evaluate_3d.main()

    metrics = json.loads((out / "metrics.json").read_text())
    assert set(metrics) == {
        "threshold_mm", "review_mm", "tuning_held", "tuning_parts", "other_held", "other_parts",
    }
    assert metrics["threshold_mm"] > 0
    assert metrics["review_mm"] is None  # bản Python chỉ có một ngưỡng


def test_limits_come_from_the_right_groups() -> None:
    """175 mẫu train còn lại: ngưỡng loại từ mọi mẫu, ngưỡng xem chỉ từ nhóm chỉnh."""
    train = [Sample("train", "good", f"{i:03}", Path(), Path(), None) for i in range(175)]
    scores = {sample: float(i) for i, sample in enumerate(train)}
    _, tune = split_held_out(train)

    limits = calibrate(scores, reject_keep=0.99, review_share=0.10)

    assert limits["threshold_mm"] == pytest.approx(np.quantile(np.arange(175), 0.99))
    tuning = np.array([scores[sample] for sample in tune])
    assert (tuning > limits["review_mm"]).sum() == limits["tuning_held"] == 7
    assert limits["tuning_parts"] == 70

    # validation và mẫu học không được kéo ngưỡng
    other = Sample("validation", "good", "999", Path(), Path(), None)
    changed = {s: v if s in set(tune) else 0.0 for s, v in scores.items()}
    with_other = calibrate({**scores, other: 1e6}, 0.99, 0.10)
    assert {k: v for k, v in with_other.items() if not k.startswith("other")} == {
        k: v for k, v in limits.items() if not k.startswith("other")
    }
    assert calibrate(changed, 0.99, 0.10)["review_mm"] == limits["review_mm"]


def test_parts_used_for_the_review_limit_are_not_counted_as_other() -> None:
    """Tỉ lệ hàng tốt bị giữ chỉ có nghĩa trên các mẫu không dùng để đặt ngưỡng xem."""
    train = [Sample("train", "good", f"{i:03}", Path(), Path(), None) for i in range(50)]
    seen = [Sample("validation", "good", f"{i:03}", Path(), Path(), None) for i in range(4)]
    learn, tune = split_held_out(train)
    scores = {s: float(i) for i, s in enumerate(tune)}  # ngưỡng xem 17: hai mẫu chỉnh bị giữ
    scores |= {s: 0.0 for s in learn} | {learn[0]: 17.5, learn[1]: None}
    scores |= dict(zip(seen, (0.0, 17.0, 17.5, 1e6)))

    limits = calibrate(scores, reject_keep=0.99, review_share=0.10)

    assert limits["review_mm"] == 17.0 and limits["tuning_held"] == 2
    assert limits["other_held"] == 3  # một mẫu học, hai mẫu validation
    assert limits["other_parts"] == 30 - 1 + 4  # mẫu không đo được không tính


def test_catches_are_also_counted_on_parts_that_were_ok() -> None:
    """Lỗi đặt trên mẫu vốn đã bị giữ thì luôn "bắt được", không nói lên gì."""
    untouched = ["OK", "REVIEW", "OK", "NG"]

    assert caught_on_ok_parts(untouched, ["NG", "REVIEW", "OK", "NG"]) == [1, 2]
    assert caught_on_ok_parts(["NG"], ["NG"]) == [0, 0]


def test_unmeasurable_parts_do_not_shift_the_groups() -> None:
    """Nhóm chỉnh phải là đúng nhóm mà các thử nghiệm khác dùng, dù có mẫu không đo được."""
    train = [Sample("train", "good", f"{i:03}", Path(), Path(), None) for i in range(50)]
    _, tune = split_held_out(train)
    scores = {s: None if s.stem == "000" else 0.5 if s in set(tune) else 9.0 for s in train}

    limits = calibrate(scores, reject_keep=0.99, review_share=0.10)

    assert limits["review_mm"] == 0.5 and limits["tuning_parts"] == 20


def test_without_a_review_share_there_is_one_limit() -> None:
    train = [Sample("train", "good", f"{i:03}", Path(), Path(), None) for i in range(10)]
    limits = calibrate({s: float(i) for i, s in enumerate(train)}, 0.5, None)

    assert limits["review_mm"] is None
    assert limits["tuning_held"] == 2  # mẫu 8 và 9 vượt 4,5 mm


def test_review_limit_never_exceeds_the_reject_limit() -> None:
    train = [Sample("train", "good", f"{i:03}", Path(), Path(), None) for i in range(10)]
    scores = {sample: float(i) for i, sample in enumerate(train)}

    limits = calibrate(scores, reject_keep=0.5, review_share=0.10)

    assert limits["review_mm"] == limits["threshold_mm"] == 4.5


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
