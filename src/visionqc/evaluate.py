"""Đánh giá: chọn ngưỡng OK/NG, đo bỏ sót (FN) và loại nhầm (FP)."""

from __future__ import annotations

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
