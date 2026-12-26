"""Kiểm thử điều kiện nhận một cách đo nhanh hơn."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from measure_speed import environment, speed_gate  # noqa: E402

PROBLEMS = ("tilted", "empty", "missing_points", "extra_object")


def _run(seconds=4.0, caught=(900, 800), held=100, unmeasurable=1000) -> dict:
    """Số đo của một bản: 1.000 mẫu cho mỗi loại lỗi, 1.000 mẫu tốt không dùng lấy ngưỡng."""
    return {
        "seconds": seconds,
        "detection": [{"kind": str(i), "detected": n / 1000} for i, n in enumerate(caught)],
        "untouched": {"OK": 880, "REVIEW": 120},
        "input_problems": {
            name: {"UNMEASURABLE": unmeasurable, **({"OK": 1000 - unmeasurable} if unmeasurable < 1000 else {})}
            for name in PROBLEMS
        },
        "other_held": held,
        "other_parts": 1000,
    }


def test_gate_accepts_a_method_that_is_faster_and_no_worse() -> None:
    result = speed_gate(_run(), _run(seconds=2.0), target_s=2.0)

    assert result == {"fast": True, "catches": True, "good": True, "problems": True, "accepted": True}


@pytest.mark.parametrize(
    ("changed", "failed"),
    [
        ({"caught": (880, 780)}, None),  # trung bình giảm đúng 2,0 điểm
        ({"caught": (900, 760)}, None),  # một loại giảm 4 điểm, trung bình vẫn 2,0
        ({"caught": (879, 779)}, "catches"),  # 2,1 điểm
        ({"held": 130}, None),  # giữ thêm đúng 3,0 điểm
        ({"held": 131}, "good"),
        ({"unmeasurable": 999}, "problems"),
    ],
)
def test_gate_rejects_each_condition_on_its_own(changed, failed) -> None:
    result = speed_gate(_run(), _run(seconds=1.0, **changed), target_s=2.0)

    assert result["accepted"] == (failed is None)
    assert [name for name, ok in result.items() if not ok] == ([failed, "accepted"] if failed else [])


def test_slow_method_needs_thirty_percent() -> None:
    before = _run(seconds=10.0)

    assert speed_gate(before, _run(seconds=7.0), target_s=2.0)["accepted"]
    almost = speed_gate(before, _run(seconds=7.1), target_s=2.0)
    assert not almost["fast"] and not almost["accepted"]


def test_program_may_use_every_core_unless_told_otherwise(monkeypatch) -> None:
    """Các script khác đặt OMP_NUM_THREADS=1 cho cả tiến trình; ở đây phải gỡ ra."""
    monkeypatch.setenv("OMP_NUM_THREADS", "1")

    assert "OMP_NUM_THREADS" not in environment()
    assert environment(cores=1)["OMP_NUM_THREADS"] == "1"
    assert environment()["PATH"]


def test_runs_on_different_parts_cannot_be_compared() -> None:
    other = _run()
    other["other_parts"] = 999
    with pytest.raises(ValueError, match="mẫu tốt"):
        speed_gate(_run(), other, target_s=2.0)

    shapes = deepcopy(_run())
    shapes["detection"].pop()
    with pytest.raises(ValueError, match="lỗi giả"):
        speed_gate(_run(), shapes, target_s=2.0)
