"""Kiểm thử chương trình C++ qua đúng cách Python gọi nó."""

import csv
import subprocess
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

from scenes import make_scene
from visionqc import cpp_engine
from visionqc.baseline3d import NEAREST_TEMPLATES, Limits, make_template
from visionqc.inspection import inspect

pytestmark = pytest.mark.skipif(
    not cpp_engine.BINARY.exists(), reason="chưa build chương trình C++ (xem README)"
)
THRESHOLD = 0.5
DATA = Path(__file__).resolve().parents[1] / "cpp/tests/data"
MARKER = cpp_engine.NetworkModel(DATA / "marker.onnx", 0.5, 40.0, 220.0, 144)  # chỉ nghi ngờ pixel đỏ
RED, YELLOW, GREY = (255, 0, 0), (255, 255, 0), 120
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


@pytest.fixture(scope="module")
def coloured(parts, tmp_path_factory):
    """Mô hình có mạng, và hai thư mục đều có 000.tiff: chỉ ảnh màu của "marked" có đốm đỏ."""
    folder = tmp_path_factory.mktemp("coloured")
    for name, scene, spot in (
        ("clean", make_scene(), None),
        ("marked", make_scene(), (slice(94, 106), slice(130, 142))),
        ("dented", make_scene(0, _dent), (slice(94, 106), slice(130, 142))),
    ):
        image = np.full((200, 200, 3), GREY, np.uint8)
        if spot:
            image[spot] = RED
        for kind in ("xyz", "rgb"):
            (folder / name / kind).mkdir(parents=True)
        tifffile.imwrite(folder / name / "xyz/000.tiff", scene, photometric="rgb")
        Image.fromarray(image).save(folder / name / "rgb/000.png")
    cpp_engine.build_model(
        folder / "model.yml.gz",
        [parts / "ref0.tiff", parts / "ref5.tiff"],
        7,
        threshold=THRESHOLD,
        network=MARKER,
    )
    return folder


def _look(coloured, name, *extra, model="model.yml.gz", rgb=True) -> int:
    command = [cpp_engine.BINARY, "inspect", "--model", coloured / model, *extra]
    if rgb:
        command += ["--rgb-dir", coloured / name / "rgb"]
    return subprocess.run(
        [*command, coloured / name / "xyz/000.tiff"], capture_output=True
    ).returncode


def _ring(picture: np.ndarray, colour: tuple[int, int, int]) -> np.ndarray:
    """Tâm (hàng, cột) trên ảnh gốc của các pixel đúng màu ``colour``; rỗng nếu không có."""
    where = np.argwhere((picture == colour).all(axis=-1))
    return where.mean(axis=0) / 2 if len(where) else where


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


def test_waiting_program_answers_each_file_at_once(parts, tmp_path) -> None:
    log = tmp_path / "log.csv"
    command = [cpp_engine.BINARY, "inspect", "--model", parts / "careful.yml.gz", "--log", log]
    names = {"good": 0, "near": 1, "dent": 2, "empty": 3, "broken": 4}
    with subprocess.Popen(
        [*command, "--stdin"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as program:
        answers = []
        for name, code in names.items():
            path = parts / f"{name}.tiff"
            program.stdin.write(f"{path}\n")  # chỉ gửi file sau khi đã nhận câu trả lời của file trước
            program.stdin.flush()
            answers.append(program.stdout.readline())
            assert program.stdout.readline() == f"DONE  {code}  {path}\n"
        program.stdin.close()
        assert program.wait() == 4

    files = [parts / f"{name}.tiff" for name in names]
    together = subprocess.run([*command, *files], capture_output=True, text=True)
    assert "".join(answers) == together.stdout
    with log.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert [row["score_mm"] for row in rows[:5]] == [row["score_mm"] for row in rows[5:]]
    assert all(datetime.fromisoformat(row["time"]).tzinfo for row in rows)


def test_waiting_program_takes_no_files_on_the_command_line(parts) -> None:
    assert _exit_code(parts, "good", extra=["--stdin"]) == 4


def test_log_of_an_older_version_is_not_mixed(parts, tmp_path) -> None:
    log = tmp_path / "log.csv"
    for old in (
        "file,verdict,reason,score_mm,threshold_mm,defects,seconds,heatmap\n",
        "file,part,row,col,verdict,reason,score_mm,threshold_mm,defects,seconds,heatmap\n",
    ):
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


def test_mark_on_the_part_is_sent_to_a_person(coloured, tmp_path) -> None:
    log = tmp_path / "log.csv"
    assert _look(coloured, "clean", "--log", log, "--heatmap-dir", tmp_path) == 0
    assert _look(coloured, "marked", "--log", log, "--heatmap-dir", tmp_path) == 1

    clean, marked = csv.DictReader(log.open(encoding="utf-8"))
    assert float(clean["appearance"]) < 0.01 and clean["defects"] == ""
    assert (marked["verdict"], marked["reason"]) == ("REVIEW", "appearance")
    row, col, peak, size, kind = marked["defects"].split(":")
    assert kind == "appearance" and float(peak) == pytest.approx(0.993, abs=0.001)
    assert 94 <= int(row) < 106 and 130 <= int(col) < 142
    assert float(size) == pytest.approx(3.4, abs=0.3)  # hình vuông cạnh 3 mm

    # Cả hai file đều tên 000: ảnh của lần sau không được đè ảnh của lần trước.
    before, after = (
        np.asarray(Image.open(tmp_path / f"{name}_colour.png")) for name in ("000", "000_2")
    )
    assert after.shape == (400, 400, 3)
    assert not len(_ring(before, YELLOW))
    assert _ring(after, YELLOW) == pytest.approx([int(row), int(col)], abs=1)


def test_shape_defect_is_circled_in_red(coloured, tmp_path) -> None:
    log = tmp_path / "log.csv"
    assert _look(coloured, "dented", "--log", log, "--heatmap-dir", tmp_path) == 2

    [row] = csv.DictReader(log.open(encoding="utf-8"))
    kinds = [defect.split(":")[-1] for defect in row["defects"].split(";")]
    assert kinds == ["shape", "appearance"]
    picture = np.asarray(Image.open(tmp_path / "000_colour.png"))
    dent, mark = ([int(v) for v in item.split(":")[:2]] for item in row["defects"].split(";"))
    ring = np.argwhere((picture == RED).all(axis=-1))
    ring = ring[~((ring >= [188, 260]) & (ring < [212, 284])).all(axis=-1)]  # trừ đốm đỏ trên vật
    assert np.hypot(*(ring - 2 * np.array(dent)).T).min() == pytest.approx(24, abs=2)
    assert _ring(picture, YELLOW) == pytest.approx(mark, abs=1)


def test_network_model_and_colour_images_go_together(coloured, parts, tmp_path) -> None:
    log = tmp_path / "log.csv"
    assert _look(coloured, "clean", "--log", log, rgb=False) == 4
    plain = [cpp_engine.BINARY, "inspect", "--model", parts / "careful.yml.gz"]
    done = subprocess.run(
        [*plain, "--rgb-dir", coloured / "clean/rgb", coloured / "clean/xyz/000.tiff"],
        capture_output=True,
    )
    assert done.returncode == 4
    assert not log.exists()  # dùng sai thì dừng ngay, không ghi dòng nào


def test_missing_colour_image_does_not_stop_the_batch(coloured, tmp_path) -> None:
    lonely, log = tmp_path / "001.tiff", tmp_path / "log.csv"
    lonely.write_bytes((coloured / "marked/xyz/000.tiff").read_bytes())

    assert _look(coloured, "marked", "--log", log, lonely) == 4

    rows = list(csv.DictReader(log.open(encoding="utf-8")))
    assert [row["verdict"] for row in rows] == ["ERROR", "REVIEW"]


def _network_options(**changes) -> list:
    options = {
        "--network": MARKER.onnx,
        "--review-network": MARKER.review,
        "--brightness-min": MARKER.brightness_min,
        "--brightness-max": MARKER.brightness_max,
        "--network-tile": MARKER.tile,
    } | {f"--{name.replace('_', '-')}": value for name, value in changes.items()}
    return [str(word) for pair in options.items() if pair[1] is not None for word in pair]


@pytest.mark.parametrize(
    "changes",
    [
        *({name: None} for name in ("network", "review_network", "brightness_min", "brightness_max", "network_tile")),
        {"review_network": 1},
        {"brightness_min": 230},
        {"network_tile": 144.5},
        {"network_tile": 208},  # lớn hơn ảnh
        {"network": DATA / "nan.onnx"},
        {"network": DATA / "make_data.py"},
        {"network": DATA / "none.onnx"},
    ],
)
def test_unusable_network_is_refused_when_building(parts, tmp_path, changes) -> None:
    out = tmp_path / "m.yml"
    command = [cpp_engine.BINARY, "build-model", "--out", out, "--threshold", "0.5"]
    done = subprocess.run(
        [*command, *_network_options(**changes), parts / "ref0.tiff"], capture_output=True
    )

    assert done.returncode == 4 and not out.exists()


def test_references_of_different_sizes_cannot_teach_the_image_size(parts, tmp_path) -> None:
    tifffile.imwrite(tmp_path / "wide.tiff", make_scene()[:-8], photometric="rgb")
    out = tmp_path / "m.yml"
    command = [cpp_engine.BINARY, "build-model", "--out", out, *_network_options()]
    done = subprocess.run(
        [*command, parts / "ref0.tiff", tmp_path / "wide.tiff"], capture_output=True
    )

    assert done.returncode == 4 and not out.exists()


def test_same_name_in_two_folders_uses_the_right_colour(coloured) -> None:
    names = ["marked", "clean", "marked", "dented", "clean"]

    results = cpp_engine.inspect_files(
        [coloured / name / "xyz/000.tiff" for name in names],
        coloured / "model.yml.gz",
        THRESHOLD,
        workers=2,
        rgb_paths=[coloured / name / "rgb/000.png" for name in names],
    )

    assert [r["verdict"] for r in results] == ["REVIEW", "OK", "REVIEW", "NG", "OK"]
    assert [r["appearance"] > 0.9 for r in results] == [True, False, True, True, False]
    assert [d["kind"] for d in results[3]["defects"]] == ["shape", "appearance"]


def test_colour_image_must_belong_to_its_scan(coloured) -> None:
    scan = coloured / "clean/xyz/000.tiff"
    for wrong in ([], [coloured / "clean/rgb/001.png"], [coloured / "clean/rgb/000.jpg"]):
        with pytest.raises(ValueError):
            cpp_engine.inspect_files(
                [scan], coloured / "model.yml.gz", THRESHOLD, 1, rgb_paths=wrong
            )


def test_unreadable_file_raises_instead_of_being_skipped(parts) -> None:
    with pytest.raises(RuntimeError, match="broken"):
        cpp_engine.inspect_files(
            [parts / "good.tiff", parts / "broken.tiff"], parts / "model.yml.gz", THRESHOLD, 1
        )


def test_demo_needs_no_data_and_checks_itself(tmp_path) -> None:
    done = subprocess.run(
        [cpp_engine.BINARY, "demo", tmp_path / "out"], capture_output=True, text=True
    )

    assert done.returncode == 0, done.stderr
    answers = [line.split()[0] for line in done.stdout.splitlines()[:4]]
    assert answers == ["OK", "REVIEW", "NG", "UNMEASURABLE"]
    assert (tmp_path / "out/pictures/deep_dent.png").exists()


@pytest.mark.parametrize("words", [["a", "b"], ["--help"]])
def test_demo_takes_one_folder_and_no_options(words, tmp_path) -> None:
    done = subprocess.run([cpp_engine.BINARY, "demo", *words], capture_output=True, cwd=tmp_path)

    assert done.returncode == 4
    assert not list(tmp_path.iterdir())
