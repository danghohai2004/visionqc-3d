"""Kiểm thử cách gọi chương trình khi đo thời gian."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from measure_speed import environment  # noqa: E402


def test_program_may_use_every_core_unless_told_otherwise(monkeypatch) -> None:
    """Các script khác đặt OMP_NUM_THREADS=1 cho cả tiến trình; ở đây phải gỡ ra."""
    monkeypatch.setenv("OMP_NUM_THREADS", "1")

    assert "OMP_NUM_THREADS" not in environment()
    assert environment(cores=1)["OMP_NUM_THREADS"] == "1"
    assert environment()["PATH"]
