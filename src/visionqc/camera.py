"""Làm xấu ảnh màu như máy ảnh thật hay gặp: nhiễu, mờ, nén, đổi cỡ, ngả màu.

``degrade`` làm xấu ngẫu nhiên, dùng khi huấn luyện. ``MILD`` và ``SEVERE`` là các kiểu cố định
để kiểm tra mạng; ``motion``, ``gamma`` và ``shifted`` cố ý không có trong ``degrade``, để
biết mạng có chịu được kiểu ảnh chưa học hay không. Mọi hàm nhận và trả ảnh RGB uint8.
"""

from __future__ import annotations

from collections.abc import Callable
from io import BytesIO

import numpy as np
from PIL import Image, ImageFilter

FILTERS = (Image.NEAREST, Image.BILINEAR, Image.LANCZOS)


def _to_uint8(image: np.ndarray) -> np.ndarray:
    return np.clip(np.round(image), 0, 255).astype(np.uint8)


def _tint(rgb: np.ndarray, gain) -> np.ndarray:
    return _to_uint8(rgb * np.asarray(gain))


def _filter(rgb: np.ndarray, kind: ImageFilter.Filter) -> np.ndarray:
    return np.asarray(Image.fromarray(rgb).filter(kind))


def _resize(rgb: np.ndarray, scale: float, how: int) -> np.ndarray:
    """Đổi cỡ rồi trả về cỡ cũ; ``NEAREST`` để lại mép răng cưa."""
    height, width = rgb.shape[:2]
    small = Image.fromarray(rgb).resize((round(width * scale), round(height * scale)), how)
    back = how if how == Image.NEAREST else Image.BICUBIC
    return np.asarray(small.resize((width, height), back))


def _compress(rgb: np.ndarray, quality: int) -> np.ndarray:
    file = BytesIO()
    Image.fromarray(rgb).save(file, "JPEG", quality=quality)
    return np.asarray(Image.open(file).convert("RGB"))


def _noise(rgb: np.ndarray, sd: float, rng: np.random.Generator) -> np.ndarray:
    return _to_uint8(rgb + sd * rng.standard_normal(rgb.shape, dtype=np.float32))


def degrade(rgb: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Một nửa số ảnh giữ nguyên; ảnh còn lại chịu vài thay đổi, theo thứ tự bất kỳ."""
    if rng.random() < 0.5:
        return rgb
    changes: list[Callable[[np.ndarray], np.ndarray]] = [
        lambda image: _tint(image, rng.uniform(0.9, 1.1, 3)),
        lambda image: _filter(image, ImageFilter.GaussianBlur(rng.uniform(0.3, 1.2))),
        lambda image: _resize(image, rng.uniform(0.6, 1.4), FILTERS[rng.integers(len(FILTERS))]),
        lambda image: _noise(image, rng.uniform(1, 8), rng),
        lambda image: _filter(image, ImageFilter.UnsharpMask(1.5, int(rng.integers(30, 121)), 0)),
        lambda image: _compress(image, int(rng.integers(50, 96))),
    ]
    for i in rng.permutation(len(changes)):
        if rng.random() < 0.5:
            rgb = changes[i](rgb)
    return rgb


def _own_rng(rgb: np.ndarray) -> np.random.Generator:
    """Mỗi ảnh một mẫu nhiễu riêng, nhưng lần nào cũng như nhau."""
    return np.random.default_rng(int(rgb.sum()))


def _dead_pixels(rgb: np.ndarray, share: float) -> np.ndarray:
    out, rng = rgb.copy(), _own_rng(rgb)
    out[rng.random(rgb.shape[:2]) < share] = 255
    return out


MILD: dict[str, Callable[[np.ndarray], np.ndarray]] = {
    "brighter": lambda rgb: _tint(rgb, 1.15),
    "darker": lambda rgb: _tint(rgb, 0.85),
    "warm": lambda rgb: _tint(rgb, (1.06, 1.0, 0.9)),
    "soft": lambda rgb: _filter(rgb, ImageFilter.GaussianBlur(0.7)),
    "sharpened": lambda rgb: _filter(rgb, ImageFilter.UnsharpMask(1.5, 80, 0)),
    "noise": lambda rgb: _noise(rgb, 3, _own_rng(rgb)),
    "jpeg": lambda rgb: _compress(rgb, 90),
    "low_resolution": lambda rgb: _resize(rgb, 0.75, Image.LANCZOS),
    "jagged": lambda rgb: _resize(rgb, 0.85, Image.NEAREST),
    "motion": lambda rgb: _to_uint8(sum(np.roll(rgb.astype(float), i, 1) for i in (-1, 0, 1)) / 3),
    "gamma": lambda rgb: _to_uint8(255 * (rgb / 255) ** 0.8),
    "shifted": lambda rgb: np.roll(rgb, 2, 1),
}
SEVERE: dict[str, Callable[[np.ndarray], np.ndarray]] = {
    "noise": lambda rgb: _noise(rgb, 6, _own_rng(rgb)),
    "jpeg": lambda rgb: _compress(rgb, 70),
    "soft": lambda rgb: _filter(rgb, ImageFilter.GaussianBlur(1.2)),
    "darker": lambda rgb: _tint(rgb, 0.7),
    "dead_pixels": lambda rgb: _dead_pixels(rgb, 0.002),
}
