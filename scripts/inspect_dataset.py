"""Kiểm tra dữ liệu MVTec 3D-AD và xuất point cloud mẫu đầu tiên.

Ví dụ:
    python scripts/inspect_dataset.py --limit 0
    python scripts/inspect_dataset.py --show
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
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--show",
        action="store_true",
        help="Mở cửa sổ Open3D để xem point cloud (cần màn hình)",
    )
    return parser.parse_args()


def resolve_dataset_root(args: argparse.Namespace) -> Path:
    if args.root is not None:
        return args.root.resolve()
    if args.config.exists():
        config = yaml.safe_load(args.config.read_text(encoding="utf-8")) or {}
        root = config.get("dataset", {}).get("root")
        if root:
            root_path = Path(root)
            if not root_path.is_absolute():
                root_path = PROJECT_ROOT / root_path
            return root_path.resolve()
    return (PROJECT_ROOT / "datasets" / "mvtec_3d_ad" / "dowel").resolve()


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


def validate_samples(root: Path, limit: int) -> list[tuple[str, float]]:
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
    return results


def save_visualizations(sample, out_dir: Path, show: bool = False) -> tuple[Path, Path]:
    """Lưu point cloud PLY + ảnh scatter PNG cho một mẫu."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import open3d as o3d

    rgb = load_rgb(sample.rgb_path)
    xyz = load_xyz(sample.xyz_path)
    mask = valid_mask(xyz)
    # Nền của MVTec 3D-AD là mặt phẳng tối nhưng vẫn có điểm 3D hợp lệ;
    # lọc theo độ sáng chỉ để hiển thị vật thể rõ hơn (không dùng khi train).
    luma = rgb.mean(axis=-1)
    fg_mask = mask & (luma > 40)
    if int(fg_mask.sum()) >= 100:
        mask = fg_mask
    points = xyz[mask]
    colors = rgb[mask].astype(np.float32) / 255.0

    out_dir.mkdir(parents=True, exist_ok=True)
    base = f"{sample.split}_{sample.defect_type}_{sample.stem}_cloud"
    ply_path = out_dir / f"{base}.ply"
    png_path = out_dir / f"{base}.png"

    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(points)
    pcd.colors = o3d.utility.Vector3dVector(colors)
    o3d.io.write_point_cloud(str(ply_path), pcd)

    # PNG: subsample để vẽ nhanh trên matplotlib
    max_points = 8000
    if len(points) > max_points:
        idx = np.linspace(0, len(points) - 1, max_points).astype(int)
        plot_points = points[idx]
        plot_colors = colors[idx]
    else:
        plot_points = points
        plot_colors = colors

    fig = plt.figure(figsize=(6, 6))
    ax = fig.add_subplot(111, projection="3d")
    ax.scatter(
        plot_points[:, 0],
        plot_points[:, 1],
        plot_points[:, 2],
        c=plot_colors,
        s=1.0,
        linewidths=0,
    )
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_zlabel("Z (m)")
    ax.set_title(f"{sample.split}/{sample.defect_type}/{sample.stem}")
    ranges = np.ptp(plot_points, axis=0)
    max_range = float(ranges.max()) if ranges.max() > 0 else 1.0
    mid = plot_points.mean(axis=0)
    ax.set_xlim(mid[0] - max_range / 2, mid[0] + max_range / 2)
    ax.set_ylim(mid[1] - max_range / 2, mid[1] + max_range / 2)
    ax.set_zlim(mid[2] - max_range / 2, mid[2] + max_range / 2)
    ax.view_init(elev=25, azim=-60)
    fig.tight_layout()
    fig.savefig(png_path, dpi=150)
    plt.close(fig)

    if show:
        o3d.visualization.draw_geometries([pcd], window_name=base)

    return png_path, ply_path


def main() -> None:
    args = parse_args()
    root = resolve_dataset_root(args)
    print_summary(root)
    validate_samples(root, args.limit)

    first_sample = list_samples(root, "train")[0]
    png_path, ply_path = save_visualizations(first_sample, args.out_dir, args.show)
    print(f"\nĐã lưu point cloud mẫu {first_sample.split}/{first_sample.defect_type}/{first_sample.stem}:")
    print(f"  PLY: {ply_path}")
    print(f"  PNG: {png_path}")


if __name__ == "__main__":
    main()
