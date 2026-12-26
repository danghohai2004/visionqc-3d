"""Dây chuyền giả: phần lớn là hàng tốt, lặp lại được."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from simulate_line import PARTS, plan  # noqa: E402

NAMES = {"good": [f"{i:03}" for i in range(20)], "hole": ["000", "001"], "bent": ["005"]}


def test_most_parts_are_good_and_the_seed_repeats() -> None:
    frames = plan(NAMES, 200, share=0.1, seed=0)

    parts = [part for frame in frames for part in frame]
    bad = sum(kind != "good" for kind, _, _ in parts) / len(parts)
    assert len(parts) == 200 * PARTS
    assert 0.07 < bad < 0.13
    assert frames == plan(NAMES, 200, share=0.1, seed=0)
    assert all(stem in NAMES[kind] and turn in range(4) for kind, stem, turn in parts)


def test_share_can_be_zero() -> None:
    assert {kind for frame in plan(NAMES, 5, share=0, seed=1) for kind, _, _ in frame} == {"good"}
