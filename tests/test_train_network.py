"""Kiểm thử việc tạo dữ liệu huấn luyện, chọn số bước và cổng kiểm tra."""

import json
import shutil
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import tifffile
import yaml
from PIL import Image

from scenes import make_scene
from visionqc import cpp_engine
from visionqc.baseline3d import Limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import train_network  # noqa: E402
from train_network import (  # noqa: E402
    GROUP_FAULTS,
    GateData,
    Part,
    RealDefect,
    ShapeFault,
    load_defects,
    load_group,
    make_data,
    make_final,
    make_halves,
    real_gate_passed,
    recheck,
    recheck_passed,
    rehearsal_data,
    run_real_gate,
    split_halves,
)

needs_program = pytest.mark.skipif(
    not cpp_engine.BINARY.exists(), reason="chưa build chương trình C++ (xem README)"
)


def _write_part(folder: Path, i: int, xyz: np.ndarray, gt: np.ndarray | None = None) -> None:
    for name, image in (("rgb", None), ("xyz", xyz), ("gt", gt)):
        if name == "gt" and gt is None:
            continue
        (folder / name).mkdir(parents=True, exist_ok=True)
        if name == "xyz":
            tifffile.imwrite(folder / f"xyz/{i:03}.tiff", xyz, photometric="rgb")
        elif name == "gt":
            Image.fromarray(gt).save(folder / f"gt/{i:03}.png")
        else:
            Image.new("RGB", (200, 200), (10 * i, 100, 50)).save(folder / f"rgb/{i:03}.png")


def _holed(xyz: np.ndarray) -> np.ndarray:
    """Mất một mảng điểm lớn: chương trình từ chối đo."""
    xyz[80:120, 130:165] = 0.0
    return xyz


def _marked(rows: slice, cols: slice, value: int = 254) -> np.ndarray:
    gt = np.zeros((200, 200), np.uint8)
    gt[rows, cols] = value
    return gt


@pytest.fixture(scope="module")
def product(tmp_path_factory) -> Path:
    """9 mẫu train (002 không đo được), 2 validation, 3 lỗi cong (001 không đo được), 2 cụt, 2 tốt."""
    root = tmp_path_factory.mktemp("product")
    for split, count in {"train": 9, "validation": 2, "test": 2}.items():
        for i in range(count):
            xyz = make_scene(3 * i)
            _write_part(
                root / split / "good", i, _holed(xyz) if (split, i) == ("train", 2) else xyz,
                _marked(slice(0), slice(0)) if split == "test" else None,
            )

    def lower(height, u, v):
        height[np.hypot(u + 8, v) < 2.5] -= 2.0

    for kind, count in {"bent": 3, "cut": 2}.items():
        for i in range(count):
            xyz = make_scene(0, lower)
            _write_part(
                root / "test" / kind, i, _holed(xyz) if (kind, i) == ("bent", 1) else xyz,
                _marked(slice(90, 110), slice(58, 78)),
            )
    return root


@pytest.fixture(scope="module")
def data(product, tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("out") / "data"
    make_data(product, out, templates=2, limits=Limits(), workers=2)
    return out


@needs_program
def test_unmeasurable_parts_are_left_out_and_counted(data) -> None:
    index = json.loads((data / "index.json").read_text())

    assert index["dropped"] == {"learn/002": "missing_points", "real/bent/001": "missing_points"}
    assert [part.stem for part in load_group(data, "learn")] == ["001", "003", "006", "007"]


@needs_program
def test_unmeasurable_defect_is_kept_as_not_ok(data) -> None:
    """Máy từ chối đo thì sản phẩm không ra OK: không học được, nhưng vẫn phải đếm."""
    names = [f"{defect.kind}/{defect.stem}" for defect in load_defects(data)]

    assert names == ["bent/000", "bent/002", "cut/000", "cut/001"]
    assert "real/bent/001" in json.loads((data / "index.json").read_text())["dropped"]


@needs_program
def test_groups_do_not_share_parts(data) -> None:
    groups = json.loads((data / "index.json").read_text())["groups"]

    # Validation đã được xem hai lần ở cổng trước, nên giờ chỉ còn dùng để lấy ngưỡng.
    assert groups["tune"] == ["004", "005", "validation_000", "validation_001"]
    assert not set(groups["learn"]) & set(groups["tune"])
    assert not {"000", "008"} & {*groups["learn"], *groups["tune"]}  # mẫu tham chiếu
    assert groups["good"] == ["test_000", "test_001"]


@needs_program
def test_good_test_parts_are_never_in_learn_or_tune(data) -> None:
    index = json.loads((data / "index.json").read_text())
    used = [*index["references"], *index["groups"]["learn"], *index["groups"]["tune"]]

    assert not any(name.startswith("test") for name in used)
    assert len(load_group(data, "good")) == 2
    assert all(not part.shapes for part in load_group(data, "good"))


@needs_program
def test_real_defect_keeps_its_own_image_measurement_and_marked_area(data) -> None:
    for defect in load_defects(data):
        assert defect.rgb[0, 0, 0] == 10 * int(defect.stem)
        assert defect.score == pytest.approx(defect.heat.max(), abs=1e-5)
        assert defect.defect.dtype == bool and defect.defect.sum() == 400
        assert defect.heat[defect.defect].max() > 3 * defect.heat[~defect.defect].mean()
        assert defect.mask.any() and not (defect.mask & ~defect.region).any()


@needs_program
@pytest.mark.parametrize("bad", ["empty", "small"])
def test_defect_without_a_usable_mask_is_an_error(product, tmp_path, bad) -> None:
    """Mask trống mà vẫn học thì lỗi thật bị dạy thành hàng tốt."""
    root = tmp_path / "product"
    shutil.copytree(product, root)
    gt = _marked(slice(0), slice(0)) if bad == "empty" else _marked(slice(9), slice(9))[:100]
    Image.fromarray(gt).save(root / "test/cut/gt/001.png")

    with pytest.raises(ValueError, match="cut/001"):
        make_data(root, tmp_path / "data", templates=2, limits=Limits(), workers=2)


def _names(**counts: int) -> list[str]:
    return [f"{kind}/{i:03}" for kind, count in counts.items() for i in range(count)]


def test_halves_are_blocks_of_neighbouring_numbers() -> None:
    """Hai ảnh liền nhau có thể chụp cùng một con, nên không được chia xen kẽ."""
    names = _names(bent=21, cut=4)

    first, second = split_halves(names[::-1], [])

    assert first == [*_names(bent=11), *_names(cut=2)]
    assert second == [f"bent/{i:03}" for i in range(11, 21)] + ["cut/002", "cut/003"]


def test_same_part_never_sits_in_both_halves() -> None:
    names = _names(bent=6, cut=6)
    groups = [["bent/002", "bent/003", "bent/004"], ["bent/000", "cut/005"], ["cut/000", "cut/001"]]

    first, second = split_halves(names, groups)

    assert {"bent/002", "bent/003", "bent/004"} <= set(second)  # nửa đang giữ nhiều hơn
    assert {"bent/000", "cut/005", "cut/000", "cut/001"} <= set(first)  # bằng nhau thì về nửa đầu


def test_every_defect_is_in_exactly_one_half() -> None:
    names = _names(bent=21, cut=22, hole=22, thread=22)

    first, second = split_halves(names, [["bent/010", "bent/011", "bent/012"], ["cut/010", "hole/011"]])

    assert sorted([*first, *second]) == names and len(names) == 87


@pytest.mark.parametrize("groups", [[["bent/009"]], [["bent/000", "bent/001"], ["bent/001", "bent/002"]]])
def test_unknown_or_repeated_name_in_same_part_is_an_error(groups) -> None:
    with pytest.raises(ValueError, match="same_part"):
        split_halves(_names(bent=3), groups)


@needs_program
def test_each_part_keeps_its_own_image_and_measurement(data) -> None:
    for group in ("learn", "tune", "good"):
        for part in load_group(data, group):
            assert part.rgb[0, 0, 0] == 10 * int(part.stem[-3:])
            assert part.score == pytest.approx(part.heat.max(), abs=1e-5)
            assert part.mask.any() and not (part.mask & ~part.region).any()
            assert np.isfinite(part.ground_xy[part.mask]).all()


@needs_program
def test_shape_faults_are_measured_where_they_were_made(data) -> None:
    for group, kinds in GROUP_FAULTS.items():
        for part in load_group(data, group):
            assert Counter(fault.kind for fault in part.shapes) == Counter(kinds)
            for fault in part.shapes:
                assert not (fault.region & ~part.region).any()  # lỗi ở mép làm vật nhỏ đi
                if fault.kind != "lost" or np.isinf(fault.score):
                    continue
                row, col = np.unravel_index((fault.heat - part.heat).argmax(), fault.heat.shape)
                assert fault.mask[max(row - 8, 0) : row + 9, max(col - 8, 0) : col + 9].any()
                assert fault.score > part.score


@needs_program
def test_unfinished_data_is_not_used(data, tmp_path) -> None:
    (tmp_path / "learn").symlink_to(data / "learn")  # có mẫu nhưng chưa có index.json

    with pytest.raises(FileNotFoundError, match="index.json"):
        load_group(tmp_path, "learn")


def _square_part(stem: str, faults: tuple[ShapeFault, ...] = ()) -> Part:
    mask = np.zeros((96, 96), dtype=bool)
    mask[8:88, 8:88] = True
    rgb = np.where(mask[..., None], 128, 5).astype(np.uint8) + np.zeros((1, 1, 3), np.uint8)
    ground_xy = np.stack(np.indices(mask.shape)[::-1], axis=-1) * 0.25
    score = 0.1 + int(stem) / 1000
    return Part(stem, rgb, np.zeros(mask.shape, np.float32), score, mask, mask, ground_xy, list(faults))


def _square_defect(name: str, score: float = 0.1) -> RealDefect:
    kind, stem = name.split("/")
    part = _square_part("000")
    area = np.zeros((96, 96), dtype=bool)
    area[30:45, 30:45] = True
    rgb = np.where(area[..., None], 250, part.rgb).astype(np.uint8)
    rgb[:3, :3] = [ord(kind[0]), int(stem), 0]  # để nhận ra ảnh trong lúc chấm; một pixel lẻ thì bị vá mất
    return RealDefect(kind, stem, rgb, part.heat, score, part.mask, part.region, area)


REAL = [f"{kind}/{i:03}" for kind in ("bent", "cut", "hole", "thread") for i in range(4)]


@pytest.fixture
def tiny_data() -> GateData:
    """20 mẫu lấy ngưỡng có điểm hình dạng 0,100–0,119; bent/003 và cut/000 bị máy từ chối đo."""
    refused = ["bent/003", "cut/000"]
    scores = {"bent/000": 0.5, "cut/001": 0.5}
    return GateData(
        learn=[_square_part(f"{i:03}") for i in range(2)],
        tune=[_square_part(f"{i:03}") for i in range(20)],
        good=[_square_part("000"), _square_part("300")],
        defects=[_square_defect(n, scores.get(n, 0.1)) for n in REAL if n not in refused],
        refused=refused,
        good_refused=1,
    )


@pytest.fixture
def small_nets(monkeypatch):
    """Chạy trọn cổng bằng mạng nhỏ nhất, để cả bài thử chỉ mất vài giây."""
    pytest.importorskip("torch", reason="cần requirements-train.txt")
    monkeypatch.setattr(train_network, "WORKERS", 0)
    monkeypatch.setattr(train_network, "BASE", 2)


@pytest.fixture
def blind(monkeypatch, small_nets) -> None:
    """Mạng giả không thấy gì, để biết trước kết quả chỉ do điểm hình dạng quyết định."""
    monkeypatch.setattr(
        "visionqc.appearance.probability", lambda nets, rgb, heat: np.zeros(heat.shape)
    )


def test_scoring_shows_the_network_only_the_tile(small_nets, monkeypatch) -> None:
    """Ngưỡng chỉ đúng khi điểm được tính trên đúng phần ảnh mà chương trình C++ cho mạng xem."""
    part = _square_part("000")
    mask = np.zeros_like(part.mask)
    mask[50:80, 40:70] = True
    rgb = part.rgb.copy()
    rgb[60:65, 45:50] = 250
    shapes = []

    def fake_probability(nets, rgb, heat):
        shapes.append((rgb.shape, heat.shape))
        return (rgb[..., 0] > 200).astype(float)

    monkeypatch.setattr("visionqc.appearance.probability", fake_probability)
    monkeypatch.setattr("visionqc.appearance.CROP", 48)

    scores = train_network._scores([], [replace(part, rgb=rgb, mask=mask, region=mask)])

    assert shapes == [((48, 48, 3), (48, 48))]
    assert scores.tolist() == [[part.score], [1.0]]


def test_each_half_is_judged_by_networks_that_never_saw_it(
    tiny_data, small_nets, tmp_path, monkeypatch
) -> None:
    """Điều quan trọng nhất của cổng: mạng chấm một ảnh lỗi thì chưa từng học ảnh đó."""
    from visionqc import appearance

    learned, judged = {}, []
    train, probability = appearance.train, appearance.probability

    def recording_train(*args, real, **options):
        net = train(*args, real=real, **options)
        learned[id(net)] = {f"{defect.kind}/{defect.stem}" for defect in real}
        return net

    def recording_probability(nets, rgb, heat):
        letter = chr(rgb[0, 0, 0])
        for name in (n for n in REAL if n[0] == letter and int(n[-3:]) == rgb[0, 0, 1]):
            judged.append((name, [id(net) for net in nets]))
        return probability(nets, rgb, heat)

    monkeypatch.setattr(appearance, "train", recording_train)
    monkeypatch.setattr(appearance, "probability", recording_probability)
    monkeypatch.setattr(train_network, "CONDITIONS", {})  # làm xấu ảnh thì mất dấu nhận ra ảnh
    run_real_gate(tmp_path, tiny_data, [["hole/001", "hole/002", "hole/003"]], steps=1)

    measured = {f"{defect.kind}/{defect.stem}" for defect in tiny_data.defects}
    assert len(learned) == 6 and sorted(name for name, _ in judged) == sorted(measured)
    for name, nets in judged:
        assert len(set(nets)) == 3
        for net in nets:
            assert name not in learned[net]
            # Các ảnh khác của cùng con đó cũng không được có mặt.
            if name in ("hole/001", "hole/002", "hole/003"):
                assert not learned[net] & {"hole/001", "hole/002", "hole/003"}
            assert learned[net] and learned[net] < measured
    assert set.union(*learned.values()) == measured


def test_network_and_shape_check_hold_the_same_share_of_good_parts() -> None:
    """Hai chương trình đặt ngưỡng riêng; lệch nhau thì bản có mạng và bản chỉ đo hình không so được."""
    configs = sorted((Path(__file__).parents[1] / "configs").glob("*.yaml"))
    shares = [yaml.safe_load(path.read_text())["threshold"]["review_share"] for path in configs]

    assert len(shares) == 2 and set(shares) == {train_network.REVIEW_SHARE}


def test_gate_counts_every_defect_once(tiny_data, blind, tmp_path) -> None:
    result = run_real_gate(tmp_path, tiny_data, [], steps=1)

    # Mạng không thấy gì: chỉ hai lỗi có điểm 0,5 mm và hai lỗi không đo được là không ra OK.
    assert result["missed"] == {"bent": [2, 4], "cut": [2, 4], "hole": [4, 4], "thread": [4, 4]}
    assert result["missed_by_shape_only"] == {"bent": 2, "cut": 2, "hole": 4, "thread": 4}
    assert result["missed_total"] == 12 and result["defects"] == 16
    assert result["gained"] == result["lost"] == []
    # 5% của 20 mẫu: một mẫu được phép vượt; mẫu tốt thứ hai (0,4 mm) và mẫu không đo được bị giữ.
    assert [half["limits"][0] for half in result["halves"].values()] == pytest.approx([0.118, 0.118])
    assert result["good_held"] == 2 and result["good_parts"] == 3
    assert json.loads((tmp_path / "real_gate.json").read_text()) == result
    assert result["status"] == "done"


def test_gate_also_judges_degraded_images_with_the_clean_limits(
    tiny_data, small_nets, tmp_path, monkeypatch
) -> None:
    """Mạng giả nghi mọi pixel sáng hơn 200: ảnh gốc chỉ lộ vùng lỗi (250), ảnh sáng lên lộ cả vật."""
    monkeypatch.setattr(
        "visionqc.appearance.probability",
        lambda nets, rgb, heat: (rgb.min(axis=2) > 200).astype(float),
    )
    changes = {"mild/bright": lambda rgb: np.minimum(rgb * 2.0, 255).astype(np.uint8),
               "severe/black": lambda rgb: np.zeros_like(rgb)}
    monkeypatch.setattr(train_network, "CONDITIONS", changes)

    result = run_real_gate(tmp_path, tiny_data, [], steps=1)

    # Ảnh gốc: thấy mọi lỗi, và chỉ mẫu tốt không đo được bị giữ (mẫu thứ hai có điểm 0,4 mm).
    assert result["missed_total"] == 0 and result["good_held"] == 2
    assert result["conditions"]["mild/bright"] == {"tune_held": 20, "good_held": 3, "missed": 0}
    # Ảnh đen: mạng không thấy gì, chỉ còn phép đo hình dạng, như test_gate_counts_every_defect_once.
    assert result["conditions"]["severe/black"] == {"tune_held": 1, "good_held": 2, "missed": 12}
    assert not result["passed"]["mild_images"]


def _result(
    bent=0, cut=0, hole=0, held=0.0, bent_alone=0, cut_alone=0, mild=(0, 0), severe=(0, 0)
) -> dict:
    return {
        "conditions": {
            name: {"tune_held": tune_held, "good_held": 21, "missed": missed}
            for name, (tune_held, missed) in (
                ("mild/noise", mild), ("mild/jpeg", (0, 0)), ("severe/noise", severe))
        },
        "missed": {"bent": [bent, 21], "cut": [cut, 22], "hole": [hole, 22], "thread": [0, 22]},
        "missed_by_shape_only": {"bent": bent_alone, "cut": cut_alone, "hole": 16, "thread": 14},
        "good_held": held,
    }


def test_gate_conditions_at_their_edges() -> None:
    everything = {"missed": True, "good": True, "bent_and_cut": True, "mild_images": True}

    assert real_gate_passed(_result(cut=2, cut_alone=2, hole=2, held=5.0, mild=(18, 8))) == everything
    assert real_gate_passed(_result(hole=5)) == {**everything, "missed": False}
    assert real_gate_passed(_result(mild=(19, 0))) == {**everything, "mild_images": False}
    assert real_gate_passed(_result(mild=(0, 9))) == {**everything, "mild_images": False}
    assert real_gate_passed(_result(severe=(91, 87))) == everything  # kiểu nặng chỉ để công bố
    assert real_gate_passed(_result(held=5.5)) == {**everything, "good": False}
    assert real_gate_passed(_result(cut=3, cut_alone=2)) == {**everything, "bent_and_cut": False}
    assert real_gate_passed(_result(bent=1, cut_alone=5)) == {**everything, "bent_and_cut": False}


def test_gate_runs_once(tiny_data, blind, tmp_path) -> None:
    run_real_gate(tmp_path, tiny_data, [], steps=1)
    before = (tmp_path / "real_gate.json").read_text()

    with pytest.raises(SystemExit, match="một lần"):
        run_real_gate(tmp_path, tiny_data, [], steps=1)
    assert (tmp_path / "real_gate.json").read_text() == before


def test_interrupted_scoring_cannot_be_repeated(tiny_data, small_nets, tmp_path, monkeypatch) -> None:
    """Dừng giữa chừng rồi chấm lại là đã được nhìn kết quả một lần."""
    def crash(*_):
        assert json.loads((tmp_path / "real_gate.json").read_text())["status"] == "started"
        raise RuntimeError("mất điện")

    monkeypatch.setattr("visionqc.appearance.probability", crash)
    with pytest.raises(RuntimeError, match="mất điện"):
        run_real_gate(tmp_path, tiny_data, [], steps=1)

    with pytest.raises(SystemExit, match="một lần"):
        run_real_gate(tmp_path, tiny_data, [], steps=1)


def test_training_can_resume_but_never_with_other_halves(
    tiny_data, blind, tmp_path, monkeypatch
) -> None:
    from visionqc import appearance

    calls, train = [], appearance.train

    def counting_train(*args, **options):
        calls.append(1)
        return train(*args, **options)

    monkeypatch.setattr(appearance, "train", counting_train)
    for groups, expected in (([], 6), ([], 0), ([["bent/001", "bent/002"]], 6)):
        calls.clear()
        run_real_gate(tmp_path, tiny_data, groups, steps=1)
        (tmp_path / "real_gate.json").unlink()
        assert len(calls) == expected


@needs_program
def test_rehearsal_never_reads_the_test_split(data, tmp_path) -> None:
    folder = tmp_path / "data"
    folder.mkdir()
    index = json.loads((data / "index.json").read_text())
    index["groups"] = {name: index["groups"][name] for name in ("learn", "tune")}
    (folder / "index.json").write_text(json.dumps(index))
    for group in ("learn", "tune"):
        (folder / group).symlink_to(data / group)

    fake = rehearsal_data(folder)

    assert fake.defects and all(defect.defect.any() for defect in fake.defects)
    assert not {part.stem for part in fake.tune} & {part.stem for part in fake.good}


@pytest.fixture
def passed_gate(data, tmp_path) -> Path:
    """Thư mục của một cổng đã đạt, dùng chung dữ liệu nhỏ ở trên."""
    folder = tmp_path / "network"
    shutil.copytree(data, folder / "data")
    (folder / "real_gate.json").write_text(json.dumps({"status": "done", "passed": {"missed": True}}))
    return folder


@pytest.fixture
def red_net(monkeypatch):
    """Thay việc huấn luyện bằng một mạng có điểm tăng theo màu đỏ; trả về tên các lỗi được học."""
    torch = pytest.importorskip("torch", reason="cần requirements-train.txt")
    pytest.importorskip("onnx", reason="cần requirements-train.txt")
    learned = []

    def trained(folder, label, data, names, steps, may_train=True):
        net = torch.nn.Conv2d(4, 1, 1).eval()
        with torch.no_grad():
            net.weight[:] = torch.tensor([10.0, 0, 0, 0])[None, :, None, None]
            net.bias[:] = -1.0
        learned.append((label, names, steps))
        return [net]

    monkeypatch.setattr(train_network, "_trained", trained)
    return learned


@needs_program
def test_final_model_judges_like_python(product, passed_gate, red_net, tmp_path) -> None:
    out = tmp_path / "final"

    result = make_final(product, passed_gate, out, 0.99, Limits(), workers=2)

    assert red_net == [("final", ["bent/000", "bent/002", "cut/000", "cut/001"], 16000)]
    # Nhóm chỉnh có bốn mẫu, 5% chưa đủ một mẫu, nên hai ngưỡng xem không giữ mẫu nào. Mẫu lệch
    # nhiều nhất vượt ngưỡng NG, vì ngưỡng đó chỉ chấp nhận 99% số mẫu.
    assert result["tune_parts"] == 4
    assert result["held"] == result["held_by_program"] == 1
    assert result["review_network"] == pytest.approx(1 / (1 + np.exp(1 - 10 * 50 / 255)), abs=2e-4)
    assert result["largest_gap"] < 1e-3
    grey = [0.299 * red + 0.587 * 100 + 0.114 * 50 for red in (0, 50)]
    assert result["brightness"] == pytest.approx([0.8 * grey[0], 1.2 * grey[1]], abs=1.5)
    assert json.loads((out / "network.json").read_text()) == result

    # 005 là mẫu đỏ nhất nhóm chỉnh, nằm đúng ngưỡng: vẫn qua. 006 đỏ hơn: phải có người xem.
    names = ("005", "006")
    edge, redder = cpp_engine.inspect_files(
        [product / f"train/good/xyz/{name}.tiff" for name in names],
        out / "model.yml.gz",
        1.0,  # bỏ qua ngưỡng NG, chỉ xét phần ảnh màu
        1,
        rgb_paths=[product / f"train/good/rgb/{name}.png" for name in names],
    )
    assert "appearance" not in [defect["kind"] for defect in edge["defects"]]
    assert "appearance" in [defect["kind"] for defect in redder["defects"]]


@needs_program
def test_final_model_that_disagrees_with_python_is_an_error(
    product, passed_gate, red_net, tmp_path, monkeypatch
) -> None:
    from visionqc import appearance

    export = appearance.export_onnx

    def wrong(nets, path, size):
        import torch

        with torch.no_grad():
            nets[0].bias += 0.1
        export(nets, path, size)

    monkeypatch.setattr(appearance, "export_onnx", wrong)
    with pytest.raises(RuntimeError, match="lệch"):
        make_final(product, passed_gate, tmp_path / "final", 0.99, Limits(), workers=2)


@pytest.mark.parametrize(
    "gate", [None, {"status": "started"}, {"status": "done", "passed": {"missed": True, "good": False}}]
)
def test_final_network_and_recheck_need_a_passed_gate(tiny_data, tmp_path, gate) -> None:
    if gate is not None:
        (tmp_path / "real_gate.json").write_text(json.dumps(gate))
    with pytest.raises(SystemExit, match="cổng"):
        make_final(tmp_path, tmp_path, tmp_path / "final", 0.99, Limits(), workers=1)
    with pytest.raises(SystemExit, match="cổng"):
        recheck(tmp_path, tiny_data, [])


@pytest.fixture
def judged_gate(tiny_data, blind, tmp_path) -> Path:
    """Cổng đã chấm bằng mạng giả không thấy gì, rồi sửa thành đã đạt."""
    run_real_gate(tmp_path, tiny_data, [], steps=1)
    path = tmp_path / "real_gate.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"passed": {"missed": True}}))
    return tmp_path


def test_recheck_repeats_the_judgement_without_touching_the_gate(tiny_data, judged_gate) -> None:
    before = (judged_gate / "real_gate.json").read_bytes()

    result = recheck(judged_gate, tiny_data, [], steps=1)

    assert (judged_gate / "real_gate.json").read_bytes() == before
    assert json.loads((judged_gate / "recheck.json").read_text()) == result
    gate = json.loads(before)
    for name in ("halves", "missed", "missed_total", "defects", "conditions", "good_held"):
        assert result[name] == gate[name], name
    assert result["passed"] == recheck_passed(result)


def test_recheck_never_trains(tiny_data, judged_gate, monkeypatch) -> None:
    """Thiếu trọng số mà lặng lẽ học lại thì mất ba tiếng, và chấm một mạng khác với mạng đã qua cổng."""
    monkeypatch.setattr("visionqc.appearance.train", lambda *_, **__: pytest.fail("đã huấn luyện"))
    (judged_gate / "real_for_B_seed1.pt").unlink()

    with pytest.raises(SystemExit, match="real_for_B_seed1.pt"):
        recheck(judged_gate, tiny_data, [], steps=1)
    assert not (judged_gate / "recheck.json").exists()


def test_recheck_conditions_at_their_edges() -> None:
    def result(missed=0, held=(0, 0), mild=(0, 0), severe=(0, 0)) -> dict:
        return _result(hole=missed, mild=mild, severe=severe) | {
            "halves": {half: {"good_held": n} for half, n in zip("AB", held)}
        }

    everything = {"missed": True, "good": True, "mild_images": True}
    assert recheck_passed(result(2, (5, 5), (18, 3), (91, 87))) == everything
    assert recheck_passed(result(missed=3)) == {**everything, "missed": False}
    assert recheck_passed(result(held=(0, 6))) == {**everything, "good": False}
    assert recheck_passed(result(mild=(19, 0))) == {**everything, "mild_images": False}
    assert recheck_passed(result(mild=(0, 4))) == {**everything, "mild_images": False}


@needs_program
def test_half_models_judge_like_python_and_never_learned_their_half(
    product, passed_gate, red_net, tmp_path
) -> None:
    results = make_halves(product, passed_gate, [], 0.99, Limits(), workers=2)

    halves = split_halves(["bent/000", "bent/001", "bent/002", "cut/000", "cut/001"], [])
    learned = {label: set(names) for label, names, _ in red_net}
    assert set(learned) == {"for_A", "for_B"}
    for label, own in zip(("for_A", "for_B"), halves):
        assert learned[label] and not learned[label] & set(own)
    for half in "AB":
        assert results[half]["held"] == results[half]["held_by_program"]
        assert results[half]["largest_gap"] < 1e-3
        assert (passed_gate / f"half_{half}/model.yml.gz").exists()
