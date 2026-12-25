"""Kiểm thử chương trình C++ qua đúng cách Python gọi nó."""

import csv
import subprocess

import numpy as np
import pytest
import tifffile

from scenes import make_scene
from visionqc import cpp_engine
from visionqc.baseline3d import NEAREST_TEMPLATES, Limits, make_template
from visionqc.inspection import inspect

pytestmark = pytest.mark.skipif(
    not cpp_engine.BINARY.exists(), reason="chưa build chương trình C++ (xem README)"
)
THRESHOLD = 0.5
REJECT = 0.9  # vết lõm 0,8 mm nằm giữa hai ngưỡng, vết lõm 2 mm vượt cả hai


def _dent(height, u, v):
    height[np.hypot(u + 8, v) < 2.5] -= 2.0


def _shallow_dent(height, u, v):
    height[np.hypot(u + 8, v) < 2.5] -= 0.8


def _empty(height, u, v):
    height[:] = 0.0


@pytest.fixture(scope="module")
def parts(tmp_path_factory):
    folder = tmp_path_factory.mktemp("parts")
    scenes = {
        "good": make_scene(40),
        "near": make_scene(0, _shallow_dent),
        "dent": make_scene(0, _dent),
        "empty": make_scene(0, _empty),
        "ref0": make_scene(0),
        "ref5": make_scene(5),
    }
    for name, xyz in scenes.items():
        tifffile.imwrite(folder / f"{name}.tiff", xyz, photometric="rgb")
    (folder / "broken.tiff").write_bytes(b"not a tiff")
    cpp_engine.build_model(
        folder / "model.yml.gz", [folder / "ref0.tiff", folder / "ref5.tiff"], 7
    )
    cpp_engine.build_model(
        folder / "careful.yml.gz",
        [folder / "ref0.tiff", folder / "ref5.tiff"],
        7,
        threshold=REJECT,
        review=THRESHOLD,
    )
    return folder


def _exit_code(parts, *names, threshold="0.5", extra=(), model="model.yml.gz"):
    command = [cpp_engine.BINARY, "inspect", "--model", parts / model]
    if threshold:
        command += ["--threshold", threshold]
    files = [parts / f"{name}.tiff" for name in names]
    return subprocess.run([*command, *extra, *files], capture_output=True).returncode


def test_exit_code_tells_the_worst_verdict(parts) -> None:
    careful = {"threshold": "", "model": "careful.yml.gz"}
    assert _exit_code(parts, "good", **careful) == 0
    assert _exit_code(parts, "good", "near", **careful) == 1
    assert _exit_code(parts, "near", "dent", "good", **careful) == 2
    assert _exit_code(parts, "dent", "empty", "near", **careful) == 3
    assert _exit_code(parts, "empty", "broken", "good", **careful) == 4


def test_threshold_below_the_review_limit_is_an_error(parts) -> None:
    careful = {"model": "careful.yml.gz"}
    assert _exit_code(parts, "good", threshold="0.6", **careful) == 0
    assert _exit_code(parts, "good", threshold="0.4", **careful) == 4


@pytest.mark.parametrize("review", ["0.6", "0", "nan", "0,1"])
def test_model_with_a_bad_review_limit_is_not_written(parts, tmp_path, review) -> None:
    out = tmp_path / "m.yml"
    command = [cpp_engine.BINARY, "build-model", "--out", out, "--threshold", "0.5"]
    done = subprocess.run(
        [*command, "--review-mm", review, parts / "ref0.tiff"], capture_output=True
    )

    assert done.returncode == 4 and not out.exists()


def test_review_reaches_python_with_its_location(parts) -> None:
    [near, dent] = cpp_engine.inspect_files(
        [parts / "near.tiff", parts / "dent.tiff"], parts / "careful.yml.gz", REJECT, 1
    )

    assert (near["verdict"], near["reason"]) == ("REVIEW", "near_limit")
    assert THRESHOLD < near["score"] <= REJECT and near["defects"]
    assert (dent["verdict"], dent["reason"]) == ("NG", "deviation")


@pytest.mark.parametrize("threshold", ["", "0", "-1", "nan", "inf", "0,5", "0.5mm"])
def test_refuses_to_judge_without_a_valid_threshold(parts, threshold) -> None:
    assert _exit_code(parts, "good", threshold=threshold) == 4


def test_default_template_count_is_the_same_as_python(parts, tmp_path) -> None:
    model = tmp_path / "model.yml"
    subprocess.run(
        [cpp_engine.BINARY, "build-model", "--out", model, parts / "ref0.tiff"], check=True
    )

    assert f"nearest: {NEAREST_TEMPLATES}\n" in model.read_text(encoding="utf-8")


def test_model_carries_the_limits_of_its_product(parts, tmp_path) -> None:
    xyz = make_scene()
    xyz[92:108, 55:75] = 0.0
    xyz[70:78, 60:140, 2] -= 0.003  # khay gợn 3 mm sát vật
    holed, references = tmp_path / "holed.tiff", [parts / "ref0.tiff", parts / "ref5.tiff"]
    tifffile.imwrite(holed, xyz, photometric="rgb")
    loose = Limits(cluster_radius_mm=3.0, max_missing_share=0.5, min_height_mm=3.5)
    cpp_engine.build_model(tmp_path / "loose.yml.gz", references, 7, limits=loose)

    [strict] = cpp_engine.inspect_files([holed], parts / "model.yml.gz", THRESHOLD, 1)
    [measured] = cpp_engine.inspect_files([holed], tmp_path / "loose.yml.gz", THRESHOLD, 1)

    assert strict["reason"] == "missing_points"
    templates = [make_template(make_scene(angle)) for angle in (0, 5)]
    expected = inspect(xyz, templates, THRESHOLD, loose).score_mm
    assert measured["score"] == pytest.approx(expected, abs=0.01)


def test_log_is_appended_and_records_failures(parts, tmp_path) -> None:
    log = tmp_path / "log.csv"
    _exit_code(parts, "good", extra=["--log", log])
    _exit_code(parts, "broken", extra=["--log", log])

    rows = list(csv.DictReader(log.open(encoding="utf-8")))

    assert [row["verdict"] for row in rows] == ["OK", "ERROR"]


def test_log_of_an_older_version_is_not_mixed(parts, tmp_path) -> None:
    log = tmp_path / "log.csv"
    old = "file,verdict,reason,score_mm,threshold_mm,defects,seconds,heatmap\n"
    log.write_text(old)

    assert _exit_code(parts, "good", extra=["--log", log]) == 4
    assert log.read_text() == old


def test_unwritable_log_is_an_error(parts, tmp_path) -> None:
    assert _exit_code(parts, "good", extra=["--log", tmp_path / "no" / "log.csv"]) == 4


def test_same_file_name_does_not_overwrite_heatmap(parts, tmp_path) -> None:
    for name in ("good", "good"):
        _exit_code(parts, name, extra=["--heatmap-dir", tmp_path])

    assert sorted(path.name for path in tmp_path.glob("*.tiff")) == ["good.tiff", "good_2.tiff"]


def test_results_keep_order_and_match_python(parts) -> None:
    names = ["dent", "good", "empty", "dent", "good"]
    paths = [parts / f"{name}.tiff" for name in names]
    templates = [make_template(make_scene(angle)) for angle in (0, 5)]

    results = cpp_engine.inspect_files(
        paths, parts / "model.yml.gz", THRESHOLD, workers=3, heatmaps=True
    )

    assert [r["verdict"] for r in results] == ["NG", "OK", "UNMEASURABLE", "NG", "OK"]
    assert results[2]["reason"] == "no_part"
    assert results[2]["score"] is None and results[2]["heat"] is None
    expected = inspect(make_scene(0, _dent), templates, THRESHOLD)
    assert results[0]["score"] == pytest.approx(expected.score_mm, abs=0.02)
    assert np.abs(results[0]["heat"] - expected.heat).max() < 0.05
    assert results[0]["defects"][0]["row"] == pytest.approx(expected.defects[0].row, abs=2)
    assert results[0]["defects"][0]["size_mm"] == pytest.approx(
        expected.defects[0].size_mm, abs=0.2
    )


@pytest.mark.parametrize("angle", [20, 70, 110, 160])
def test_matches_python_for_every_axis_direction(parts, tmp_path, angle) -> None:
    """Chiều trục dài quyết định lưới voxel, nên hai bản phải chọn cùng chiều."""
    xyz = make_scene(angle, _dent)
    tifffile.imwrite(tmp_path / "part.tiff", xyz, photometric="rgb")
    templates = [make_template(make_scene(angle)) for angle in (0, 5)]

    [result] = cpp_engine.inspect_files(
        [tmp_path / "part.tiff"], parts / "model.yml.gz", THRESHOLD, 1
    )

    expected = inspect(xyz, templates, THRESHOLD).score_mm
    assert result["score"] == pytest.approx(expected, abs=1e-4)


def test_unreadable_file_raises_instead_of_being_skipped(parts) -> None:
    with pytest.raises(RuntimeError, match="broken"):
        cpp_engine.inspect_files(
            [parts / "good.tiff", parts / "broken.tiff"], parts / "model.yml.gz", THRESHOLD, 1
        )
