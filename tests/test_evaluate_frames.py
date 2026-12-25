"""Kiểm thử cách xếp khung và cách chấm cổng cho khung nhiều sản phẩm."""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from evaluate_frames import Placement, judge, plan_frames  # noqa: E402

LIMITS = (0.30, 0.40)  # ngưỡng xem, ngưỡng NG


def test_every_part_appears_in_all_four_directions() -> None:
    frames = plan_frames(23)
    good = Counter((p.part, p.turns) for frame in frames for p in frame if not p.fault)

    assert good == Counter((part, turns) for part in range(23) for turns in range(4))
    assert Counter(p.part for frame in frames for p in frame if p.fault) == Counter(range(23))
    assert all(3 <= len(frame) <= 6 for frame in frames)
    assert plan_frames(23) == frames


def _part(verdict="OK", score=0.1, row=100, col=100, reason="") -> dict:
    return {"verdict": verdict, "score": score, "row": row, "col": col, "reason": reason}


def _run(found=None, alone=None, fault="", pairs=(), max_held=0) -> dict:
    """Một khung một sản phẩm, đặt ở (100, 100), mỗi pixel 0,25 mm."""
    return judge(
        [[Placement(0, 0, fault)]],
        [[(100.0, 100.0)]],
        [[_part()] if found is None else found],
        [_part() if alone is None else alone],
        list(pairs),
        LIMITS,
        pixel_mm=0.25,
        max_held=max_held,
    )["passed"]


ALL = {"separated": True, "same_score": True, "touching": True, "held": True}


def test_gate_passes_when_everything_agrees() -> None:
    assert _run() == ALL


def test_every_part_must_be_found_at_its_place() -> None:
    assert _run(found=[_part(), _part(row=300)])["separated"] is False
    assert _run(found=[_part(row=108)]) == ALL  # lệch 2 mm
    assert _run(found=[_part(row=109)])["separated"] is False


def test_score_may_move_only_a_little() -> None:
    assert _run(found=[_part(score=0.119)]) == ALL
    assert _run(found=[_part(score=0.13)])["same_score"] is False


def test_verdict_may_change_only_beside_a_limit() -> None:
    near = _part("REVIEW", 0.305)
    assert _run(found=[near], alone=_part(score=0.295), fault="cut")["same_score"] is True
    lost = _part("UNMEASURABLE", None, reason="missing_points")
    assert _run(found=[lost], fault="cut")["same_score"] is False
    assert _run(found=[lost], alone=lost, fault="cut")["same_score"] is True


def test_merged_parts_must_not_be_ok() -> None:
    touching = _part("UNMEASURABLE", None, reason="parts_touching")
    assert _run(pairs=[[touching], [_part(), _part()]]) == ALL  # tách được thì OK là đúng
    assert _run(pairs=[[_part()]])["touching"] is False


def test_held_good_parts_are_averaged_over_the_directions() -> None:
    held = _part("REVIEW", 0.31)
    assert _run(found=[held], alone=held)["held"] is False  # 1/4 lần > 0
    assert _run(found=[held], alone=held, max_held=1)["held"] is True
    assert _run(found=[held], alone=held, fault="cut")["held"] is True  # có lỗi: không tính
    with pytest.raises(ValueError):
        judge([], [], [], [], [], LIMITS, 0.25, 0)
