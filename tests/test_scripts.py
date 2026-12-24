"""Kiểm thử phần dùng chung của các script."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from evaluate_3d import output_dir  # noqa: E402
from inspect_dataset import check_labels  # noqa: E402


def test_each_product_has_its_own_results() -> None:
    assert output_dir(Path("data/dowel"), "cpp") != output_dir(Path("data/cable_gland"), "cpp")
    assert output_dir(Path("data/dowel"), "cpp") != output_dir(Path("data/dowel"), "python")


def test_unknown_label_is_an_error() -> None:
    names = {0: "good", 255: "bent"}
    check_labels(np.array([[0, 255]], dtype=np.uint8), names, "bent/000")

    with pytest.raises(ValueError, match="bent/000.*254"):
        check_labels(np.array([[0, 254]], dtype=np.uint8), names, "bent/000")
