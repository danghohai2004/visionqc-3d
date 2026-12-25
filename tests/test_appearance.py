"""Kiểm thử mạng nhìn ảnh màu: đầu vào, file ONNX, cách lấy ảnh học và việc huấn luyện."""

import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch", reason="cần requirements-train.txt")
onnx = pytest.importorskip("onnx", reason="cần requirements-train.txt")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from train_network import Part, ShapeFault  # noqa: E402
from visionqc.appearance import (  # noqa: E402
    LEARNED,
    UNSEEN,
    CROP,
    VISIBLE_MM,
    SurfaceNet,
    crop_part,
    draw_example,
    export_onnx,
    network_input,
    probability,
    train,
)


def test_input_is_scaled_and_deviation_is_capped() -> None:
    rgb = np.full((32, 32, 3), 255, np.uint8)
    x = network_input(rgb, np.full((32, 32), 5.0))

    assert x.shape == (4, 32, 32) and x.dtype == np.float32
    assert x[:3].max() == 1.0 and x[3].max() == 2.0


def test_input_keeps_channel_order_and_position() -> None:
    rgb = np.zeros((16, 24, 3), np.uint8)
    rgb[3, 5] = (51, 102, 204)
    heat = np.zeros((16, 24))
    heat[3, 5] = 0.5

    assert network_input(rgb, heat)[:, 3, 5] == pytest.approx([0.2, 0.4, 0.8, 0.5])


def test_network_keeps_the_image_size() -> None:
    assert SurfaceNet(base=2)(torch.zeros(1, 4, 64, 64)).shape == (1, 1, 64, 64)


def test_exported_file_returns_probabilities(tmp_path) -> None:
    export_onnx(SurfaceNet(base=2).eval(), tmp_path / "n.onnx", size=(64, 64))
    graph = onnx.load(tmp_path / "n.onnx").graph

    assert [i.name for i in graph.input] == ["image"]
    assert [o.name for o in graph.output] == ["probability"]
    assert graph.node[-1].op_type == "Sigmoid"


@pytest.mark.parametrize("training", [True, False])
def test_export_leaves_the_network_as_it_was(tmp_path, training) -> None:
    net = SurfaceNet(base=2).train(training)
    export_onnx(net, tmp_path / "n.onnx", size=(64, 64))

    assert all(module.training is training for module in net.modules())


def _part(stem: str, seed: int) -> Part:
    """Vật vuông 12 mm ở giữa ảnh 64×64, mỗi pixel 0,25 mm, có đủ mọi lỗi hình dạng giả."""
    rng = np.random.default_rng(seed)
    mask = np.zeros((64, 64), dtype=bool)
    mask[8:56, 8:56] = True
    rgb = np.where(mask[..., None], rng.integers(110, 150, (64, 64, 3)), 5).astype(np.uint8)
    heat = np.where(mask, rng.uniform(0, 0.2, mask.shape), 0).astype(np.float32)
    ground_xy = np.stack(np.indices(mask.shape)[::-1], axis=-1) * 0.25
    shapes = []
    for kind in ("dent", "hollow", "lost", "bulge", "cut"):
        row, col = rng.integers(12, 40, 2)
        where = np.zeros_like(mask)
        where[row : row + 12, col : col + 12] = True
        shapes.append(ShapeFault(kind, np.where(where, 2, heat), where, mask, 2.0))
    return Part(stem, rgb, heat, float(heat.max()), mask, mask, ground_xy, shapes)


@pytest.fixture(scope="module")
def parts() -> list[Part]:
    return [_part(f"{i:03}", i) for i in range(4)]


def test_learned_and_unseen_kinds_do_not_overlap() -> None:
    assert not set(LEARNED) & set(UNSEEN)


def test_training_never_draws_an_unseen_kind(parts) -> None:
    rng = np.random.default_rng(0)
    drawn = [draw_example(parts[i % 4], parts, LEARNED, rng)[0] for i in range(500)]
    kinds = Counter(kind for faults in drawn for kind in faults)

    assert set(kinds) == set(LEARNED)
    assert min(kinds.values()) > 50
    assert 90 < drawn.count([]) < 160  # khoảng một phần tư số ảnh không có lỗi
    assert max(map(len, drawn)) > 2  # một ảnh có thể mang nhiều lỗi


def test_drawn_mask_marks_where_the_image_changed(parts) -> None:
    rng = np.random.default_rng(0)
    for i in range(100):
        part = parts[i % 4]
        faults, x, mask = draw_example(part, parts, LEARNED, rng)
        changed = (x != network_input(part.rgb, part.heat)).any(axis=0)
        assert mask.any() == bool(faults)
        assert not (changed & ~mask).any()


def test_refused_faults_are_never_drawn(parts) -> None:
    refused = ShapeFault("lost", np.zeros((64, 64)), parts[0].mask, parts[0].mask, np.inf)
    part = Part(**{**vars(parts[0]), "shapes": [refused]})
    rng = np.random.default_rng(1)

    assert all(draw_example(part, parts, ("lost",), rng)[0] == [] for _ in range(50))


def test_faults_the_network_cannot_see_are_never_drawn(parts) -> None:
    """Lỗi quá nông không hiện trên đầu vào nào; dạy nó là dạy mạng báo nhầm."""
    part = parts[0]
    where = part.shapes[0].mask
    faint, clear = (
        ShapeFault("dent", part.heat + rise * where, where, part.mask, 1.0)
        for rise in (VISIBLE_MM - 0.05, VISIBLE_MM + 0.05)
    )
    rng = np.random.default_rng(0)

    def drawn(fault) -> bool:
        only = Part(**{**vars(part), "shapes": [fault]})
        return any(draw_example(only, parts, ("dent",), rng)[0] for _ in range(50))

    assert drawn(clear) and not drawn(faint)


def test_same_seed_gives_the_same_network(parts) -> None:
    first, again, other = (
        train(parts, LEARNED, steps=3, seed=seed, base=2, device="cpu").state_dict()
        for seed in (0, 0, 1)
    )

    assert all(torch.equal(first[name], again[name]) for name in first)
    assert not all(torch.equal(first[name], other[name]) for name in first)


def test_network_learns_one_obvious_mark(parts) -> None:
    net = train(parts, ("lost",), steps=200, seed=0, base=2, device="cpu")
    held_back = _part("new", 99)
    fault = next(fault for fault in held_back.shapes if fault.kind == "lost")

    inside = probability(net, held_back.rgb, fault.heat)
    assert inside.shape == (64, 64)
    assert inside[fault.mask].mean() > 0.5 and inside[~fault.mask].mean() < 0.1
    assert probability(net, held_back.rgb, held_back.heat).max() < 0.5


def test_number_of_workers_does_not_change_the_result(parts) -> None:
    alone, shared = (
        train(parts, LEARNED, steps=3, seed=0, base=2, device="cpu", workers=n) for n in (0, 2)
    )

    weights = zip(alone.state_dict().values(), shared.state_dict().values())
    assert all(torch.equal(a, b) for a, b in weights)


@pytest.mark.parametrize("turns", [0, 1, 2, 3])
def test_crop_is_centred_and_keeps_pixels_sharp(turns) -> None:
    image = torch.rand(1, 2, 400, 400)
    half = CROP // 2

    crop = crop_part(image, torch.tensor([float(turns)]), torch.tensor([[250.0, 180.0]]))

    expected = image[..., 180 - half : 180 + half, 250 - half : 250 + half]
    assert torch.allclose(crop, torch.rot90(expected, turns, (2, 3)), atol=1e-3)


def test_finished_network_is_ready_to_score(parts) -> None:
    net = train(parts, LEARNED, steps=3, seed=0, base=2, device="cpu")

    assert not any(module.training for module in net.modules())


def test_network_still_in_training_mode_is_refused(parts) -> None:
    """Chấm điểm ở chế độ học vừa sai kết quả, vừa làm hỏng số liệu của BatchNorm."""
    with pytest.raises(ValueError, match="eval"):
        probability(SurfaceNet(base=2).train(), parts[0].rgb, parts[0].heat)
