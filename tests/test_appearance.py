"""Kiểm thử mạng nhìn ảnh màu: đầu vào, cỡ ảnh ra và file ONNX."""

import numpy as np
import pytest

torch = pytest.importorskip("torch", reason="cần requirements-train.txt")
onnx = pytest.importorskip("onnx", reason="cần requirements-train.txt")

from visionqc.appearance import SurfaceNet, export_onnx, network_input  # noqa: E402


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
