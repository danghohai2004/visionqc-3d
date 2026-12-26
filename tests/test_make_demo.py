"""Kiểm thử ảnh động minh hoạ: chọn sản phẩm không thiên vị, và hiện đúng những gì chương trình trả lời."""

import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from make_demo import CELL, COLOURS, HEADER, caption, choose, draw, marks, save_gif  # noqa: E402

NAMES = {
    "good": [f"{i:03}" for i in range(21)],
    **{kind: [f"{i:03}" for i in range(10)] for kind in ("bent", "cut", "hole", "thread")},
}


def test_scene_has_two_good_parts_and_one_of_each_defect() -> None:
    scene = choose(NAMES, seed=0)

    kinds = Counter(kind for kind, _, _ in scene)
    assert kinds == {"good": 2, "bent": 1, "cut": 1, "hole": 1, "thread": 1}
    assert len(set(scene)) == 6
    assert all(stem in NAMES[kind] and turns in range(4) for kind, stem, turns in scene)


def test_same_seed_gives_the_same_scene() -> None:
    assert choose(NAMES, seed=0) == choose(NAMES, seed=0)
    assert len({tuple(choose(NAMES, seed)) for seed in range(5)}) == 5


def _mark(row, col, peak, kind="appearance") -> dict:
    return {"row": row, "col": col, "peak": peak, "size_mm": 1.0, "kind": kind}


def test_close_marks_become_one() -> None:
    first, near, far = _mark(100, 100, 0.9), _mark(120, 120, 0.8), _mark(100, 141, 0.7)

    assert marks([first, near, far]) == [first, far]


def test_shape_and_surface_marks_stay_apart() -> None:
    both = [_mark(100, 100, 1.2, "shape"), _mark(100, 100, 0.9)]

    assert marks(both) == both


@pytest.mark.parametrize(
    ("verdict", "kind", "text", "alarming"),
    [
        ("OK", "good", "actually: good", False),
        ("NG", "bent", "actually: bent", False),
        ("REVIEW", "good", "actually: good", False),
        ("OK", "cut", "missed: cut", True),
        ("UNMEASURABLE", "hole", "actually: hole", False),
    ],
)
def test_missed_defect_is_said_to_be_missed(verdict, kind, text, alarming) -> None:
    assert caption(verdict, kind) == (text, alarming)


def _part(cell: int, verdict: str, defects=()) -> dict:
    row, col = divmod(cell, 3)
    return {"row": row * CELL + CELL // 2, "col": col * CELL + CELL // 2, "verdict": verdict,
            "defects": list(defects)}


def _changed(before: Image.Image, after: Image.Image) -> list[int]:
    """Các ô (0–5) có pixel thay đổi, không tính dòng tiêu đề."""
    differ = (np.asarray(before) != np.asarray(after)).any(axis=2)[HEADER:]
    return [i for i in range(6)
            if differ[i // 3 * CELL : (i // 3 + 1) * CELL, i % 3 * CELL : (i % 3 + 1) * CELL].any()]


@pytest.mark.parametrize("verdict", ["OK", "REVIEW", "NG", "UNMEASURABLE"])
def test_every_verdict_gets_its_own_label_in_its_own_cell(verdict) -> None:
    picture = Image.new("RGB", (3 * CELL, 2 * CELL))
    parts = [_part(4, verdict), _part(0, "OK")]

    empty = draw(picture, parts, 0, "Inspecting", None)
    one = draw(picture, parts, 1, "Inspecting", None)
    both = draw(picture, parts, 2, "Inspecting", None)

    assert empty.size == (3 * CELL, 2 * CELL + HEADER)
    assert _changed(empty, one) == [4]
    assert _changed(one, both) == [0]
    others = [draw(picture, [_part(4, v)], 1, "Inspecting", None)
              for v in ("OK", "REVIEW", "NG", "UNMEASURABLE") if v != verdict]
    assert all(_changed(one, other) == [4] for other in others)


def test_marks_are_drawn_where_the_defect_is() -> None:
    picture = Image.new("RGB", (3 * CELL, 2 * CELL))
    plain = np.asarray(draw(picture, [_part(4, "NG")], 1, "", None)).astype(int)
    marked = draw(picture, [_part(4, "NG", [_mark(500, 520, 1.0, "shape")])], 1, "", None)

    rows, cols = np.nonzero((np.asarray(marked) != plain).any(axis=2))

    assert (rows.min() + rows.max()) / 2 - HEADER == pytest.approx(500, abs=1)
    assert (cols.min() + cols.max()) / 2 == pytest.approx(520, abs=1)


def test_gif_keeps_every_step_and_its_time(tmp_path) -> None:
    steps = [(Image.new("RGB", (400, 200), (60 * i, 0, 0)), 100 * (i + 1)) for i in range(4)]

    save_gif(steps, tmp_path / "demo.gif", width=200)

    with Image.open(tmp_path / "demo.gif") as gif:
        assert gif.size == (200, 100) and gif.n_frames == 4 and gif.info["loop"] == 0
        times = []
        for i in range(gif.n_frames):
            gif.seek(i)
            times.append(gif.info["duration"])
    assert times == [100, 200, 300, 400]


@pytest.mark.parametrize("verdict", ["OK", "REVIEW", "NG"])
def test_gif_keeps_the_colour_of_the_verdict(verdict, tmp_path) -> None:
    """Ảnh có hàng nghìn màu xám ngả màu thì nhãn nhỏ dễ bị gộp vào một màu xỉn."""
    noise = np.random.default_rng(0).integers(0, 256, (400, 600, 1)) * [1.0, 0.97, 0.9]
    image = Image.fromarray((noise + np.random.default_rng(1).integers(0, 12, (400, 600, 3))).clip(0, 255).astype(np.uint8))
    image.paste(COLOURS[verdict], (280, 180, 320, 200))

    save_gif([(image, 100), (image.rotate(180), 100)], tmp_path / "demo.gif", width=600)

    with Image.open(tmp_path / "demo.gif") as gif:
        shown = gif.convert("RGB").getpixel((300, 190))
    assert np.abs(np.subtract(shown, COLOURS[verdict])).max() <= 8
