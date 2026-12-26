"""Kiểm thử các chỉ số đánh giá."""

import numpy as np
import pytest

from visionqc.evaluate import (
    auroc,
    confusion,
    review_limits,
    threshold_from_good,
    upper_bound,
)


def test_auroc_perfect_reversed_and_tied() -> None:
    assert auroc([3, 4], [1, 2]) == 1.0
    assert auroc([1, 2], [3, 4]) == 0.0
    assert auroc([1, 1], [1, 1]) == 0.5


def test_auroc_partial_order() -> None:
    # cặp (lỗi, tốt) xếp đúng: 3>1, 3>2, 1.5>1 → 3/4
    assert auroc([3, 1.5], [1, 2]) == 0.75


def test_auroc_rejects_empty_class() -> None:
    with pytest.raises(ValueError):
        auroc([], [1.0])


def test_threshold_keeps_requested_share_of_good_parts() -> None:
    good = np.arange(1, 101, dtype=float)

    assert (good > threshold_from_good(good, 0.95)).sum() == 5
    assert (good > threshold_from_good(good, 1.0)).sum() == 0


def test_confusion_counts_missed_defects_and_false_rejects() -> None:
    result = confusion([0.1, 0.9, 0.2, 0.8, 0.5], [False, False, True, True, True], 0.5)

    # đúng bằng ngưỡng vẫn là OK
    assert result == {"TP": 1, "FN": 2, "FP": 1, "TN": 1}


def test_upper_bound_matches_known_values() -> None:
    # 0 lỗi trên n mẫu: 1 - 0,05^(1/n)
    assert upper_bound(0, 26) == pytest.approx(0.1088, abs=1e-4)
    assert upper_bound(0, 300) == pytest.approx(0.0099, abs=1e-4)
    # giá trị tra bảng Clopper-Pearson 95% một phía cho 2/100
    assert upper_bound(2, 100) == pytest.approx(0.0616, abs=1e-4)
    assert upper_bound(5, 5) == 1.0


def test_upper_bound_rejects_impossible_counts() -> None:
    with pytest.raises(ValueError):
        upper_bound(3, 2)


def test_one_score_keeps_the_requested_share() -> None:
    assert review_limits([np.arange(1, 101)], 0.10) == [90]


def test_two_scores_share_one_budget() -> None:
    up = np.arange(100)

    assert review_limits([up, up[::-1]], 0.10) == [94, 94]  # 5 mẫu mỗi bên, tổng 10%


def test_overlapping_scores_use_the_whole_budget() -> None:
    up = np.arange(100)

    assert review_limits([up, 2 * up], 0.10) == [89, 178]  # cùng 10 mẫu ở cả hai


def test_equal_good_scores_never_exceed_the_budget() -> None:
    # một nửa số điểm bằng nhau: không giữ lại quá mức chỉ vì các điểm trùng nhau
    scores = np.array([0.0] * 50 + [1.0] * 50)

    assert (scores > review_limits([scores], 0.10)[0]).mean() <= 0.10


def test_review_limits_reject_missing_scores() -> None:
    with pytest.raises(ValueError):
        review_limits([[1.0, np.nan]], 0.10)
    with pytest.raises(ValueError):
        review_limits([[]], 0.10)
