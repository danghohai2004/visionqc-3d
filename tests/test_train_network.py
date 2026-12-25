"""Kiểm thử việc tạo dữ liệu huấn luyện, chọn số bước và cổng kiểm tra."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

from scenes import make_scene
from visionqc import cpp_engine
from visionqc.baseline3d import Limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import train_network  # noqa: E402
from train_network import (  # noqa: E402
    GATE_MARKS,
    GROUP_FAULTS,
    Part,
    ShapeFault,
    best_step,
    choose_steps,
    gate_passed,
    gate_result,
    load_group,
    make_data,
    refuse_third_run,
    run_gate,
    score_group,
)

needs_program = pytest.mark.skipif(
    not cpp_engine.BINARY.exists(), reason="chưa build chương trình C++ (xem README)"
)


@pytest.fixture(scope="module")
def data(tmp_path_factory) -> Path:
    """Dữ liệu tạo từ 9 mẫu train và 2 mẫu validation; train/002 mất một mảng điểm."""
    root = tmp_path_factory.mktemp("product")
    for split, count in {"train": 9, "validation": 2}.items():
        folder = root / split / "good"
        for name in ("rgb", "xyz"):
            (folder / name).mkdir(parents=True)
        for i in range(count):
            xyz = make_scene(3 * i)
            if (split, i) == ("train", 2):
                xyz[80:120, 130:165] = 0.0
            tifffile.imwrite(folder / f"xyz/{i:03}.tiff", xyz, photometric="rgb")
            Image.new("RGB", (200, 200), (10 * i, 100, 50)).save(folder / f"rgb/{i:03}.png")
    out = tmp_path_factory.mktemp("out") / "data"
    make_data(root, out, templates=2, limits=Limits(), workers=2)
    return out


@needs_program
def test_unmeasurable_parts_are_left_out_and_counted(data) -> None:
    index = json.loads((data / "index.json").read_text())

    assert index["dropped"] == {"learn/002": "missing_points"}
    assert [part.stem for part in load_group(data, "learn")] == ["001", "003", "006", "007"]


@needs_program
def test_groups_do_not_share_parts(data) -> None:
    groups = json.loads((data / "index.json").read_text())["groups"]

    assert groups["tune"] == ["004", "005"]
    assert not set(groups["learn"]) & set(groups["tune"])
    assert not {"000", "008"} & {*groups["learn"], *groups["tune"]}  # mẫu tham chiếu
    assert groups["gate"] == ["000", "001"]  # của validation


@needs_program
def test_each_part_keeps_its_own_image_and_measurement(data) -> None:
    for group in GROUP_FAULTS:
        for part in load_group(data, group):
            assert part.rgb[0, 0, 0] == 10 * int(part.stem)
            assert part.score == pytest.approx(part.heat.max(), abs=1e-5)
            assert part.mask.any() and not (part.mask & ~part.region).any()
            assert np.isfinite(part.ground_xy[part.mask]).all()


@needs_program
def test_shape_faults_are_measured_where_they_were_made(data) -> None:
    for group, kinds in GROUP_FAULTS.items():
        for part in load_group(data, group):
            assert Counter(fault.kind for fault in part.shapes) == Counter(kinds)
            for fault in part.shapes:
                if fault.kind != "cut":
                    continue
                row, col = np.unravel_index((fault.heat - part.heat).argmax(), fault.heat.shape)
                assert fault.mask[max(row - 8, 0) : row + 9, max(col - 8, 0) : col + 9].any()
                assert fault.score > part.score


@needs_program
def test_cut_at_the_edge_shrinks_the_region(data) -> None:
    """Chương trình chỉ thấy vật sau khi bị cụt, nên vùng vật cũng phải là vùng đó."""
    shrunk = 0
    for part in load_group(data, "gate"):
        for fault in part.shapes:
            assert not (fault.region & ~part.region).any()
            shrunk += fault.region.sum() < part.region.sum()
            if fault.kind == "bulge":
                np.testing.assert_array_equal(fault.region, part.region)
    assert shrunk > 0


@needs_program
def test_unfinished_data_is_not_used(data, tmp_path) -> None:
    (tmp_path / "learn").symlink_to(data / "learn")  # có mẫu nhưng chưa có index.json

    with pytest.raises(FileNotFoundError, match="index.json"):
        load_group(tmp_path, "learn")


def test_best_step_is_the_shortest_of_the_best() -> None:
    curve = [
        {"steps": steps, "caught": caught}
        for steps, caught in ((500, 0.7), (1000, 0.9), (1500, 0.8), (2000, 0.9))
    ]

    assert best_step(curve) == 1000


def _square_part(stem: str, faults: list[ShapeFault]) -> Part:
    mask = np.zeros((96, 96), dtype=bool)
    mask[8:88, 8:88] = True
    rgb = np.where(mask[..., None], 128, 5).astype(np.uint8) + np.zeros((1, 1, 3), np.uint8)
    ground_xy = np.stack(np.indices(mask.shape)[::-1], axis=-1) * 0.25
    return Part(stem, rgb, np.zeros(mask.shape, np.float32), 0.1, mask, mask, ground_xy, faults)


def test_every_mark_and_shape_fault_gets_both_scores() -> None:
    """Dùng một mạng giả: xác suất lỗi bằng độ lệch màu so với màu gốc của vật."""
    refused = ShapeFault("lost", np.zeros((96, 96)), *[np.ones((96, 96), bool)] * 2, np.inf)
    measured = ShapeFault("cut", np.zeros((96, 96)), *[np.ones((96, 96), bool)] * 2, 0.7)
    parts = [_square_part("000", [refused, measured]), _square_part("001", [measured])]

    def see(rgb, heat):
        return np.abs(rgb.astype(float).mean(axis=-1) - 128) / 128 * (rgb[..., 0] > 20)

    good, faults = score_group(see, parts, GATE_MARKS)

    np.testing.assert_allclose(good, [[0.1, 0.1], [0.0, 0.0]])
    assert {name: scores.shape for name, scores in faults.items()} == {
        "rough 3 mm": (4, 16), "rough 7 mm": (4, 16),
        "scratch 5 mm": (4, 16), "scratch 10 mm": (4, 16),
        "lost": (4, 1), "cut": (4, 2),
    }
    assert (faults["cut"][2:] == good).all()  # điểm của chính mẫu đó khi chưa có lỗi
    assert (faults["scratch 10 mm"][0] == 0.1).all()  # vết màu không đổi điểm hình dạng
    assert (faults["scratch 10 mm"][1] > 0).all()
    assert faults["lost"][0, 0] == np.inf  # máy từ chối đo nên không thể ra OK
    assert (faults["cut"][0] == 0.7).all()


def test_gate_counts_what_does_not_come_out_ok() -> None:
    order = np.arange(100) / 100  # nhóm chỉnh: hai điểm xếp ngược nhau
    tune = np.stack([order, order[::-1]])
    good = np.array([[0.1, 0.99, 0.1], [0.1, 0.1, 0.95]])
    faults = {
        "scratch 5 mm": np.array([[0.1, 0.1, 0.1], [0.94, 0.95, 0.1], [0.1] * 3, [0.1] * 3]),
        # mẫu thứ hai vốn đã bị giữ lại khi chưa có lỗi, nên bắt được nó không phải công của máy
        "cut": np.array(
            [[0.92, 0.95, 0.1, np.inf], [0.0, 0.0, 0.95, 0.0], [0.1, 0.99, 0.1, 0.1], [0.1] * 4]
        ),
    }

    result = gate_result(tune, good, faults)

    assert result["limits"] == [0.94, 0.94] and result["shape_only_limit"] == 0.89
    assert result["held"] == 2 and result["parts"] == 3
    assert result["caught"] == {"scratch 5 mm": [1, 3], "cut": [3, 4]}
    assert result["caught_by_shape_only"] == {"scratch 5 mm": 0, "cut": 3}
    assert result["caught_on_ok_parts"] == {"scratch 5 mm": [1, 3], "cut": [2, 3]}


def _gate(rough=184, cut=100, cut_alone=100, held=0) -> dict:
    return {
        "held": held,
        "caught": {"rough 3 mm": [rough, 184], "scratch 5 mm": [184, 184], "cut": [cut, 184]},
        "caught_by_shape_only": {"rough 3 mm": 0, "scratch 5 mm": 0, "cut": cut_alone},
    }


def test_gate_needs_all_three_conditions() -> None:
    everything = {"surface": True, "shape": True, "good": True}

    assert gate_passed(_gate(rough=166, cut=97, held=5), max_held=5) == everything
    assert gate_passed(_gate(rough=165), max_held=5) == {**everything, "surface": False}
    assert gate_passed(_gate(cut=96), max_held=5) == {**everything, "shape": False}
    assert gate_passed(_gate(held=6), max_held=5) == {**everything, "good": False}


def test_gate_refuses_a_third_run(tmp_path) -> None:
    path = tmp_path / "gate.json"
    assert refuse_third_run(path) == []
    path.write_text(json.dumps([{"steps": 1}]))
    assert refuse_third_run(path) == [{"steps": 1}]
    path.write_text(json.dumps([{"steps": 1}, {"steps": 2}]))

    with pytest.raises(SystemExit, match="hai lần"):
        refuse_third_run(path)


@pytest.fixture
def tiny_run(monkeypatch) -> list[str]:
    """Chạy trọn lệnh trên hai mẫu nhỏ; trả về tên các nhóm đã được đọc."""
    pytest.importorskip("torch", reason="cần requirements-train.txt")
    where = np.zeros((96, 96), dtype=bool)
    where[30:45, 30:45] = True
    heat = np.where(where, 1.0, 0.0).astype(np.float32)
    inside = _square_part("", []).mask
    read = []

    def load(_, group: str) -> list[Part]:
        read.append(group)
        faults = [ShapeFault(kind, heat, where, inside, 1.0) for kind in set(GROUP_FAULTS[group])]
        return [_square_part(f"{i:03}", faults) for i in range(2)]

    monkeypatch.setattr(train_network, "load_group", load)
    monkeypatch.setattr(train_network, "STEP_CHOICES", (1, 2))
    monkeypatch.setattr(train_network, "WORKERS", 0)
    return read


def test_choosing_steps_never_reads_the_gate_parts(tiny_run, tmp_path) -> None:
    chosen = choose_steps(tmp_path)

    assert json.loads((tmp_path / "steps.json").read_text()) == chosen
    assert chosen["steps"] in (1, 2) and [p["steps"] for p in chosen["curve"]] == [1, 2]
    assert all(0 <= point["caught"] <= 1 for point in chosen["curve"])
    assert set(tiny_run) == {"learn", "tune"}


def test_gate_records_every_seed_and_stops_after_two_runs(tiny_run, tmp_path) -> None:
    (tmp_path / "steps.json").write_text(json.dumps({"steps": 1}))

    run_gate(tmp_path, max_held=5)
    run_gate(tmp_path, max_held=5, reuse=1)
    runs = json.loads((tmp_path / "gate.json").read_text())

    assert [run["weights_from"] for run in runs] == [1, 1]
    for first, second in zip(runs[0]["seeds"], runs[1]["seeds"]):
        assert first == second  # cùng mạng, cùng cách tính điểm thì phải ra cùng kết quả

    assert [[result["seed"] for result in run["seeds"]] for run in runs] == [[0, 1, 2]] * 2
    for result in runs[0]["seeds"]:
        assert set(result["caught"]) == {
            "rough 3 mm", "rough 7 mm", "scratch 5 mm", "scratch 10 mm", "bulge", "cut",
        }
        assert set(result["passed"]) == {"surface", "shape", "good"}
    assert len(list(tmp_path.glob("gate*_seed*.pt"))) == 3
    with pytest.raises(SystemExit):
        run_gate(tmp_path, max_held=5)
