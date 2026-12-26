"""Kiểm tra dữ liệu MVTec 3D-AD đã tải: đủ file, đúng cỡ, nhãn lỗi đúng.

Ví dụ:
    python scripts/inspect_dataset.py --config configs/cable_gland.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from visionqc.mvtec3d import (  # noqa: E402
    dataset_summary,
    list_samples,
    load_gt,
    load_label_names,
    load_rgb,
    load_xyz,
    valid_mask,
)

DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "config.yaml"
DEFAULT_OUT_DIR = PROJECT_ROOT / "results"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Số mẫu tối đa để kiểm tra shape/invalid pixel (0 = tất cả)",
    )
    return parser.parse_args()


def resolve_dataset_root(args: argparse.Namespace) -> Path:
    if args.root is not None:
        return args.root.resolve()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    return (PROJECT_ROOT / config["dataset"]["root"]).resolve()


def print_summary(root: Path) -> None:
    summary = dataset_summary(root)
    print(f"Dataset root: {root}")
    print("Số mẫu theo split:")
    for split, counts in summary.items():
        detail = ", ".join(f"{name}={count}" for name, count in counts.items())
        print(f"  {split}: {detail}")

    names = sorted(load_label_names(root).items())
    print("Nhãn GT (class_ids.json): " + ", ".join(f"{v}={name}" for v, name in names))


def check_labels(gt: np.ndarray, names: dict[int, str], sample: str) -> None:
    unknown = set(np.unique(gt).tolist()) - names.keys()
    if unknown:
        raise ValueError(f"Mask của {sample} có nhãn lạ: {sorted(unknown)}")


def validate_samples(root: Path, limit: int) -> None:
    samples = []
    for split in ("train", "validation", "test"):
        samples.extend(list_samples(root, split))
    if limit > 0:
        samples = samples[:limit]
    if not samples:
        raise SystemExit("Không có mẫu nào để kiểm tra.")

    print(f"\nKiểm tra {len(samples)} mẫu (shape, dtype, điểm invalid)...")
    names = load_label_names(root)
    results: list[tuple[str, float]] = []
    for sample in samples:
        rgb = load_rgb(sample.rgb_path)
        xyz = load_xyz(sample.xyz_path)
        if rgb.shape[:2] != xyz.shape[:2]:
            raise ValueError(
                f"Lệch kích thước RGB/XYZ ở {sample.defect_type}/{sample.stem}"
            )
        if sample.gt_path is not None:
            gt = load_gt(sample.gt_path)
            if gt.shape != xyz.shape[:2]:
                raise ValueError(
                    f"Lệch kích thước GT/XYZ ở {sample.defect_type}/{sample.stem}"
                )
            check_labels(gt, names, f"{sample.defect_type}/{sample.stem}")

        invalid_pct = 100.0 * (1.0 - float(valid_mask(xyz).mean()))
        name = f"{sample.split}/{sample.defect_type}/{sample.stem}"
        results.append((name, invalid_pct))

    worst_name, worst_invalid = max(results, key=lambda item: item[1])
    values = [value for _, value in results]
    print(f"  RGB/XYZ/GT hợp lệ; shape ảnh: {xyz.shape[:2]}")
    print(
        "  invalid pixel %: "
        f"min={min(values):.2f} | mean={np.mean(values):.2f} | "
        f"max={worst_invalid:.2f} ({worst_name})"
    )


def main() -> None:
    args = parse_args()
    root = resolve_dataset_root(args)
    print_summary(root)
    validate_samples(root, args.limit)


if __name__ == "__main__":
    main()
