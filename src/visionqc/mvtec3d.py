"""Đọc dữ liệu MVTec 3D-AD (RGB, XYZ, ground-truth mask)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image

SPLITS = ("train", "validation", "test")


@dataclass(frozen=True)
class Sample:
    """Một mẫu dữ liệu MVTec 3D-AD."""

    split: str
    defect_type: str
    stem: str
    rgb_path: Path
    xyz_path: Path
    gt_path: Path | None = None

    @property
    def is_good(self) -> bool:
        return self.defect_type == "good"


def load_label_names(root: str | Path) -> dict[int, str]:
    """Tên của từng giá trị trong mask, mỗi sản phẩm một bộ khác nhau."""
    names = json.loads((Path(root) / "class_ids.json").read_text(encoding="utf-8"))
    return {int(value): name for value, name in names.items()}


def _find_xyz(xyz_dir: Path, stem: str) -> Path:
    for suffix in (".tiff", ".tif"):
        path = xyz_dir / f"{stem}{suffix}"
        if path.exists():
            return path
    raise FileNotFoundError(
        f"Không tìm thấy file XYZ cho mẫu {stem!r} trong {xyz_dir}"
    )


def _samples_in_folder(
    split: str, defect_type: str, folder: Path, *, allow_missing_gt: bool
) -> list[Sample]:
    rgb_dir = folder / "rgb"
    xyz_dir = folder / "xyz"
    gt_dir = folder / "gt"
    if not rgb_dir.is_dir():
        raise FileNotFoundError(f"Không tìm thấy thư mục RGB: {rgb_dir}")

    samples: list[Sample] = []
    for rgb_path in sorted(rgb_dir.glob("*.png")):
        stem = rgb_path.stem
        xyz_path = _find_xyz(xyz_dir, stem)

        gt_path: Path | None = None
        if gt_dir.is_dir():
            candidate = gt_dir / f"{stem}.png"
            if candidate.exists():
                gt_path = candidate
        if gt_path is None and not (defect_type == "good" and allow_missing_gt):
            raise FileNotFoundError(
                f"Không tìm thấy ground-truth cho mẫu {defect_type}/{stem}"
            )

        samples.append(
            Sample(
                split=split,
                defect_type=defect_type,
                stem=stem,
                rgb_path=rgb_path,
                xyz_path=xyz_path,
                gt_path=gt_path,
            )
        )
    if not samples:
        raise FileNotFoundError(f"Không có ảnh RGB nào trong {rgb_dir}")
    # File thừa nghĩa là thiếu ảnh RGB; bỏ qua thì số mẫu bị hụt mà không ai biết.
    known = {sample.stem for sample in samples}
    for path in [*xyz_dir.glob("*.tif*"), *gt_dir.glob("*.png")]:
        if path.stem not in known:
            raise FileNotFoundError(f"Không tìm thấy ảnh RGB cho {path}")
    return samples


def list_samples(
    root: str | Path, split: str, defect_type: str | None = None
) -> list[Sample]:
    """Liệt kê các mẫu của một split, ghép cặp RGB/XYZ (và GT với test)."""
    root = Path(root)
    if split not in SPLITS:
        raise ValueError(f"split phải là một trong {SPLITS}, nhận {split!r}")

    if split in ("train", "validation"):
        if defect_type not in (None, "good"):
            raise ValueError(
                f"split {split!r} chỉ có mẫu 'good', nhận {defect_type!r}"
            )
        return _samples_in_folder(
            split,
            "good",
            root / split / "good",
            allow_missing_gt=True,
        )

    test_dir = root / "test"
    if not test_dir.is_dir():
        raise FileNotFoundError(f"Không tìm thấy thư mục test: {test_dir}")

    defect_types = (
        [defect_type]
        if defect_type is not None
        else sorted(p.name for p in test_dir.iterdir() if p.is_dir())
    )
    samples: list[Sample] = []
    for name in defect_types:
        folder = test_dir / name
        if not folder.is_dir():
            raise FileNotFoundError(f"Không tìm thấy thư mục test/{name}")
        samples.extend(
            _samples_in_folder(
                split, name, folder, allow_missing_gt=(name == "good")
            )
        )
    return samples


def dataset_summary(root: str | Path) -> dict[str, dict[str, int]]:
    """Đếm số mẫu theo split và loại (defect_type)."""
    summary: dict[str, dict[str, int]] = {}
    for split in SPLITS:
        counts: dict[str, int] = {}
        for sample in list_samples(root, split):
            counts[sample.defect_type] = counts.get(sample.defect_type, 0) + 1
        summary[split] = counts
    return summary


def load_rgb(path: str | Path) -> np.ndarray:
    """Đọc ảnh RGB thành mảng uint8 (H, W, 3)."""
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.uint8)


def load_xyz(path: str | Path) -> np.ndarray:
    """Đọc ảnh XYZ TIFF thành mảng float32 (H, W, 3), đơn vị mét."""
    xyz = tifffile.imread(path)
    if xyz.ndim != 3 or xyz.shape[-1] != 3:
        raise ValueError(f"XYZ phải có shape (H, W, 3), nhận {xyz.shape}")
    return xyz.astype(np.float32, copy=False)


def valid_mask(xyz: np.ndarray) -> np.ndarray:
    """Mask các pixel có điểm 3D hợp lệ (hữu hạn và không phải (0, 0, 0))."""
    if xyz.ndim != 3 or xyz.shape[-1] != 3:
        raise ValueError(f"XYZ phải có shape (H, W, 3), nhận {xyz.shape}")
    finite = np.isfinite(xyz).all(axis=-1)
    non_zero = np.any(xyz != 0.0, axis=-1)
    return finite & non_zero


def points_from_xyz(xyz: np.ndarray) -> np.ndarray:
    """Chuyển ảnh XYZ thành mảng điểm (N, 3) chỉ gồm pixel hợp lệ."""
    return xyz[valid_mask(xyz)].astype(np.float32, copy=False)


def load_gt(path: str | Path) -> np.ndarray:
    """Đọc ground-truth mask thành mảng uint8 (H, W)."""
    with Image.open(path) as image:
        return np.asarray(image.convert("L"), dtype=np.uint8)


def binary_mask(gt: np.ndarray) -> np.ndarray:
    """Chuyển mask nhiều nhãn thành mask nhị phân (True = có lỗi)."""
    return np.asarray(gt) > 0
