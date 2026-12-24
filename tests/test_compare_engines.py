"""Kiểm thử script đối chiếu: nó phải bắt được khi hai bản khác nhau."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare_engines import compare  # noqa: E402


def _rows(**scores):
    rows = {}
    for name, value in scores.items():
        kind = "good" if name.startswith("good") else "bent"
        measured = isinstance(value, float)
        rows["test", kind, name] = {
            "verdict": "" if measured else "UNMEASURABLE",
            "reason": "" if measured else value,
            "score_mm": str(value) if measured else "",
        }
    return rows


BASE = dict(good1=0.3, good2=0.49, bent1=0.9, bent2="no_part")


@pytest.mark.parametrize(
    ("change", "problems"),
    [
        ({}, 0),
        ({"good2": 0.51}, 0),  # sát ngưỡng thì được phép khác
        ({"bent1": 0.4}, 2),  # đổi kết luận, và AUROC giảm
        ({"bent2": "extra_object"}, 1),
        ({"good1": "no_part"}, 1),
    ],
)
def test_compare_flags_real_disagreements(change, problems) -> None:
    report = compare(_rows(**BASE), _rows(**{**BASE, **change}), 0.5)

    assert len(report["problems"]) == problems


def test_compare_refuses_different_sample_lists() -> None:
    with pytest.raises(ValueError):
        compare(_rows(**BASE), _rows(good1=0.3), 0.5)
