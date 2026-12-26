"""Đánh giá: chọn ngưỡng OK/NG, đo bỏ sót (FN) và loại nhầm (FP)."""

from __future__ import annotations

from math import comb

import numpy as np
from numpy.typing import ArrayLike


def auroc(defect: ArrayLike, good: ArrayLike) -> float:
    """Xác suất một mẫu lỗi có điểm cao hơn một mẫu tốt (hoà tính 0,5)."""
    defect, good = np.ravel(defect), np.sort(np.ravel(good))
    if not len(defect) or not len(good):
        raise ValueError("Cần cả mẫu lỗi và mẫu tốt để tính AUROC")
    below = np.searchsorted(good, defect, side="left").mean()
    below_or_equal = np.searchsorted(good, defect, side="right").mean()
    return float((below + below_or_equal) / 2 / len(good))


def threshold_from_good(scores: ArrayLike, keep: float) -> float:
    """Ngưỡng để tỉ lệ ``keep`` mẫu tốt (validation) được chấp nhận."""
    return float(np.quantile(np.ravel(scores), keep))


def review_limits(scores: ArrayLike, share: float) -> list[float]:
    """Ngưỡng của từng loại điểm, sao cho không quá ``share`` mẫu tốt vượt ngưỡng nào.

    ``scores`` có dạng (số loại điểm, số mẫu tốt). Mọi loại dùng cùng một thứ hạng,
    nên chỉ có một con số phải chọn, và không cần nhìn mẫu lỗi.
    """
    scores = np.asarray(scores, dtype=float)
    if scores.ndim != 2 or not scores.shape[1] or np.isnan(scores).any():
        raise ValueError("Cần bảng điểm (số loại điểm, số mẫu tốt), không có ô trống")
    allowed = share * scores.shape[1] + 1e-9
    for limits in np.sort(scores, axis=1).T:
        if (scores > limits[:, None]).any(axis=0).sum() <= allowed:
            break
    return limits.tolist()


def confusion(scores: ArrayLike, is_defect: ArrayLike, threshold: float) -> dict[str, int]:
    """Đếm TP/FN/FP/TN; điểm lớn hơn ngưỡng là NG."""
    rejected = np.ravel(scores) > threshold
    defect = np.ravel(is_defect).astype(bool)
    return {
        "TP": int((rejected & defect).sum()),
        "FN": int((~rejected & defect).sum()),
        "FP": int((rejected & ~defect).sum()),
        "TN": int((~rejected & ~defect).sum()),
    }


def upper_bound(errors: int, total: int, confidence: float = 0.95) -> float:
    """Tỉ lệ lỗi thật cao nhất còn phù hợp với ``errors``/``total`` quan sát được.

    Cận trên một phía Clopper-Pearson; 0 lỗi trên ít mẫu không có nghĩa là 0%.
    """
    if not 0 <= errors <= total or total == 0:
        raise ValueError(f"Không hợp lệ: {errors} lỗi trên {total} mẫu")
    if errors == total:
        return 1.0
    low, high = errors / total, 1.0
    for _ in range(50):
        rate = (low + high) / 2
        at_most = sum(
            comb(total, k) * rate**k * (1 - rate) ** (total - k)
            for k in range(errors + 1)
        )
        if at_most > 1 - confidence:
            low = rate
        else:
            high = rate
    return high
