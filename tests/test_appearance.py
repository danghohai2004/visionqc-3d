"""Kiểm thử mạng nhìn ảnh màu: đầu vào, file ONNX, cách lấy ảnh học và việc huấn luyện."""

import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch", reason="cần requirements-train.txt")
onnx = pytest.importorskip("onnx", reason="cần requirements-train.txt")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from train_network import Part, RealDefect, ShapeFault  # noqa: E402
from visionqc.appearance import (  # noqa: E402
    CROP,
    LEARNED,
    VISIBLE_LIGHT,
    VISIBLE_MM,
    SurfaceNet,
    _Examples,
    crop_part,
    draw_example,
    export_onnx,
    network_input,
    probability,
    train,
)
from visionqc.inspection import SURFACE_PIXELS  # noqa: E402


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


def test_exported_file_has_one_input_and_one_output(tmp_path) -> None:
    export_onnx([SurfaceNet(base=2).eval()] * 3, tmp_path / "n.onnx", size=(64, 64))
    graph = onnx.load(tmp_path / "n.onnx").graph

    assert [i.name for i in graph.input] == ["image"]
    assert [o.name for o in graph.output] == ["probability"]
    assert sum(node.op_type == "Sigmoid" for node in graph.node) == 3


def test_export_refuses_networks_that_are_not_ready(tmp_path) -> None:
    for nets in ([], [SurfaceNet(base=2).eval(), SurfaceNet(base=2).train()]):
        with pytest.raises(ValueError):
            export_onnx(nets, tmp_path / "n.onnx", size=(64, 64))
    assert not (tmp_path / "n.onnx").exists()


def test_export_leaves_the_networks_ready_for_scoring(tmp_path) -> None:
    net = SurfaceNet(base=2).eval()
    export_onnx([net], tmp_path / "n.onnx", size=(64, 64))

    assert not any(module.training for module in net.modules())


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
        shapes.append(ShapeFault(kind, rgb, np.where(where, 2, heat), where, mask, 2.0))
    return Part(stem, rgb, heat, float(heat.max()), mask, mask, ground_xy, shapes)


@pytest.fixture(scope="module")
def parts() -> list[Part]:
    return [_part(f"{i:03}", i) for i in range(4)]


def _defect(stem: str, seed: int) -> RealDefect:
    """Lỗi thật trên một vật lệch hẳn về góc ảnh; vùng lỗi 6×6 pixel nằm trong vật."""
    part = _part(stem, seed)
    corner = np.zeros_like(part.mask)
    corner[2:26, 2:26] = True
    area = np.zeros_like(part.mask)
    area[10:16, 6:12] = True
    grey = np.where(area, 200, np.where(corner, 90, 5)).astype(np.uint8)
    rgb = np.repeat(grey[..., None], 3, axis=2)
    return RealDefect("hole", stem, rgb, part.heat, 0.3, corner, corner, area)


def test_every_learned_kind_is_drawn(parts) -> None:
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
        faults, x, mask, inside = draw_example(part, parts, LEARNED, rng)
        changed = (x != network_input(part.rgb, part.heat)).any(axis=0)
        assert mask.any() == bool(faults)
        assert not (changed & ~mask).any()
        assert inside is part.mask


def test_real_defects_make_up_their_share(parts) -> None:
    """Một phần tư số ảnh không có lỗi; ảnh còn lại một nửa là lỗi thật."""
    real = [_defect(f"{i:03}", i) for i in range(3)]
    rng = np.random.default_rng(0)
    drawn = [draw_example(parts[i % 4], parts, LEARNED, rng, real)[0] for i in range(2000)]

    assert drawn.count([]) / 2000 == pytest.approx(0.25, abs=0.04)
    assert drawn.count(["hole"]) / 2000 == pytest.approx(0.375, abs=0.04)


def test_real_mask_follows_its_own_image(parts) -> None:
    """Ảnh, bản đồ lệch, vùng lỗi và tâm cắt phải cùng của một mẫu."""
    real = [_defect(f"{i:03}", i) for i in range(3)]
    rng, seen = np.random.default_rng(0), 0
    for i in range(200):
        faults, x, mask, inside = draw_example(parts[i % 4], parts, LEARNED, rng, real)
        if faults != ["hole"]:
            continue
        seen += 1
        [defect] = [d for d in real if np.array_equal(x, network_input(d.rgb, d.heat))]
        assert mask is defect.defect and inside is defect.mask
    assert seen > 40


def test_training_images_are_cut_around_the_defective_part(parts) -> None:
    real = [_defect("000", 0)]
    examples = _Examples(parts, LEARNED, 60, 0, real)
    centres = []
    for x, _, centre, _ in (examples[i] for i in range(60)):
        if np.array_equal(x[4] > 0, real[0].defect):
            centres.append(centre)

    assert len(centres) > 10
    assert np.abs(np.mean(centres, axis=0) - 13.5).max() < 8  # tâm vật ở góc, không phải giữa ảnh


def test_half_of_the_training_images_are_degraded(parts, monkeypatch) -> None:
    """Chỉ ảnh màu bị làm xấu; bản đồ lệch, vùng lỗi, góc xoay và tâm cắt giữ nguyên."""
    real = [_defect(f"{i:03}", i) for i in range(3)]
    now = [_Examples(parts, LEARNED, 200, 0, real)[i] for i in range(200)]
    monkeypatch.setattr("visionqc.appearance.degrade", lambda rgb, rng: rgb)
    clean = [_Examples(parts, LEARNED, 200, 0, real)[i] for i in range(200)]

    changed = [not np.array_equal(a[0][:3], b[0][:3]) for a, b in zip(now, clean)]
    assert 70 < sum(changed) < 130
    for a, b in zip(now, clean):
        assert np.array_equal(a[0][3:], b[0][3:])
        assert np.array_equal(a[1], b[1]) and np.array_equal(a[2], b[2]) and a[3] == b[3]


def test_real_defects_change_what_is_learned(parts) -> None:
    without, again, with_real = (
        train(parts, LEARNED, steps=3, seed=0, base=2, device="cpu", real=real).state_dict()
        for real in ((), (), [_defect("000", 0)])
    )

    assert all(torch.equal(without[name], again[name]) for name in without)
    assert not all(torch.equal(without[name], with_real[name]) for name in without)


def test_probability_is_the_mean_of_the_networks(parts) -> None:
    nets = [SurfaceNet(base=2).eval() for _ in range(3)]
    alone = [probability([net], parts[0].rgb, parts[0].heat) for net in nets]

    together = probability(nets, parts[0].rgb, parts[0].heat)

    assert not np.allclose(alone[0], alone[1])
    np.testing.assert_allclose(together, np.mean(alone, axis=0), atol=1e-6)


def test_probability_needs_a_network(parts) -> None:
    with pytest.raises(ValueError, match="mạng"):
        probability([], parts[0].rgb, parts[0].heat)


def test_refused_faults_are_never_drawn(parts) -> None:
    refused = ShapeFault(
        "lost", parts[0].rgb, np.zeros((64, 64)), parts[0].mask, parts[0].mask, np.inf
    )
    part = Part(**{**vars(parts[0]), "shapes": [refused]})
    rng = np.random.default_rng(1)

    assert all(draw_example(part, parts, ("lost",), rng)[0] == [] for _ in range(50))


def test_faults_the_network_cannot_see_are_never_drawn(parts) -> None:
    """Lỗi quá nông không hiện trên đầu vào nào; dạy nó là dạy mạng báo nhầm."""
    part = parts[0]
    where = part.shapes[0].mask
    faint, clear = (
        ShapeFault("dent", part.rgb, part.heat + rise * where, where, part.mask, 1.0)
        for rise in (VISIBLE_MM - 0.05, VISIBLE_MM + 0.05)
    )
    rng = np.random.default_rng(0)

    def drawn(fault) -> bool:
        only = Part(**{**vars(part), "shapes": [fault]})
        return any(draw_example(only, parts, ("dent",), rng)[0] for _ in range(50))

    assert drawn(clear) and not drawn(faint)


def _shaded(part: Part, levels: int, pixels: int) -> Part:
    """``part`` chỉ còn một vết lõm quá nông cho bản đồ lệch, làm ``pixels`` pixel sáng lên."""
    fault = part.shapes[0]
    rgb = part.rgb.copy()
    rows, cols = (axis[:pixels] for axis in np.nonzero(fault.mask))
    rgb[rows, cols] += np.uint8(levels)
    only = ShapeFault("dent", rgb, part.heat, fault.mask, part.mask, 1.0)
    return Part(**{**vars(part), "shapes": [only]})


@pytest.mark.parametrize(
    ("levels", "pixels", "taught"),
    [(VISIBLE_LIGHT, SURFACE_PIXELS, True), (VISIBLE_LIGHT - 1, 60, False), (40, SURFACE_PIXELS - 1, False)],
)
def test_shallow_dent_is_taught_when_the_light_shows_it(parts, levels, pixels, taught) -> None:
    part = _shaded(parts[0], levels, pixels)
    rng = np.random.default_rng(0)

    drawn = [draw_example(part, parts, ("dent",), rng) for _ in range(50)]

    assert any(kinds for kinds, *_ in drawn) == taught


def test_drawn_dent_carries_its_light_at_different_strengths(parts) -> None:
    part = _shaded(parts[0], 40, 60)
    fault, rng = part.shapes[0], np.random.default_rng(0)
    before = network_input(part.rgb, part.heat)[:3]

    rises = []
    for _ in range(80):
        kinds, x, mask, _ = draw_example(part, parts, ("dent",), rng)
        if kinds:
            np.testing.assert_array_equal(mask, fault.mask)
            change = (x[:3] - before) * 255
            assert np.abs(change[:, ~fault.mask]).max() == 0
            rises.append(change.max())
    assert min(rises) >= 0.7 * 40 - 1 and max(rises) <= 1.3 * 40 + 1 and np.ptp(rises) > 10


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

    inside = probability([net], held_back.rgb, fault.heat)
    assert inside.shape == (64, 64)
    assert inside[fault.mask].mean() > 0.5 and inside[~fault.mask].mean() < 0.1
    assert probability([net], held_back.rgb, held_back.heat).max() < 0.5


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
        probability([SurfaceNet(base=2).train()], parts[0].rgb, parts[0].heat)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="cần card đồ họa")
def test_graphics_card_scores_like_the_processor() -> None:
    """Ngưỡng tính trên card, còn trạm chạy bằng CPU: lệch 0,001 đủ để đổi kết luận một sản phẩm."""
    torch.manual_seed(0)
    net = SurfaceNet(base=12).eval()
    with torch.no_grad():
        net.head.weight *= 1000  # mạng đã học đổi từ 0 sang 1 rất gắt, nên sai số nhỏ bị phóng to
        net.head.bias[:] = 0
    rng = np.random.default_rng(0)
    rgb, heat = rng.integers(0, 256, (64, 64, 3), np.uint8), rng.uniform(0, 1, (64, 64))

    on_processor = probability([net], rgb, heat)
    on_card = probability([net.cuda()], rgb, heat)

    assert np.ptp(on_processor) > 0.5
    np.testing.assert_allclose(on_card, on_processor, atol=1e-4)
