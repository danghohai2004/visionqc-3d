"""Chạy baseline 3D: mẫu từ train, ngưỡng từ validation, đánh giá trên test.

Ví dụ:
    python scripts/evaluate_3d.py
    python scripts/evaluate_3d.py --workers 4 --figures 0
"""

from __future__ import annotations

import os

# Mỗi tiến trình con dùng 1 luồng; phải đặt trước khi import numpy/open3d.
os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from multiprocessing import get_context  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from inspect_dataset import (  # noqa: E402  (cũng thêm src/ vào sys.path)
    DEFAULT_CONFIG,
    DEFAULT_OUT_DIR,
    resolve_dataset_root,
)
from visionqc.baseline3d import Template, anomaly_map, make_template  # noqa: E402
from visionqc.evaluate import auroc, confusion, threshold_from_good  # noqa: E402
from visionqc.mvtec3d import (  # noqa: E402
    Sample,
    binary_mask,
    list_samples,
    load_gt,
    load_rgb,
    load_xyz,
)

_templates: list[Template] = []


def _set_templates(templates: list[Template]) -> None:
    _templates[:] = templates


def _template_of(sample: Sample) -> Template:
    return make_template(load_xyz(sample.xyz_path))


def _score(sample: Sample) -> tuple[np.ndarray, float]:
    start = time.perf_counter()
    heat = anomaly_map(load_xyz(sample.xyz_path), _templates)
    return heat.astype(np.float32), time.perf_counter() - start


def save_figure(path: Path, sample: Sample, heat: np.ndarray, threshold: float) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    gt = binary_mask(load_gt(sample.gt_path))
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2))
    axes[0].imshow(load_rgb(sample.rgb_path))
    axes[0].set_title(f"{sample.defect_type}/{sample.stem}")
    axes[1].imshow(gt, cmap="gray")
    axes[1].set_title("ground truth")
    image = axes[2].imshow(heat, vmin=0, vmax=2 * threshold, cmap="inferno")
    axes[2].set_title(f"score {heat.max():.2f} mm (ngưỡng {threshold:.2f})")
    fig.colorbar(image, ax=axes[2], fraction=0.046)
    for ax in axes:
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR / "baseline3d")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument(
        "--figures", type=int, default=6, help="Số ảnh FN và FP tệ nhất cần lưu"
    )
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    template_count = config["baseline3d"]["templates"]
    keep = config["threshold"]["validation_keep"]

    train = list_samples(root, "train")
    chosen = np.linspace(0, len(train) - 1, min(template_count, len(train))).astype(int)
    validation, test = list_samples(root, "validation"), list_samples(root, "test")

    context = get_context("spawn")
    with context.Pool(args.workers) as pool:
        templates = pool.map(_template_of, [train[i] for i in chosen])
    with context.Pool(args.workers, _set_templates, (templates,)) as pool:
        results = pool.map(_score, validation + test, chunksize=1)

    scores = np.array([heat.max() for heat, _ in results])
    val_scores, test_scores = scores[: len(validation)], scores[len(validation) :]
    heats = np.stack([heat for heat, _ in results[len(validation) :]])
    threshold = threshold_from_good(val_scores, keep)

    kinds = np.array([sample.defect_type for sample in test])
    defect = kinds != "good"
    masks = np.stack([binary_mask(load_gt(sample.gt_path)) for sample in test])
    metrics = {
        "templates": len(templates),
        "threshold_mm": threshold,
        "image_auroc": auroc(test_scores[defect], test_scores[~defect]),
        "pixel_auroc": auroc(heats[masks], heats[~masks]),
        **confusion(test_scores, defect, threshold),
        "per_defect": {
            str(kind): {
                "auroc": auroc(test_scores[kinds == kind], test_scores[~defect]),
                "missed": int((test_scores[kinds == kind] <= threshold).sum()),
                "total": int((kinds == kind).sum()),
            }
            for kind in np.unique(kinds[defect])
        },
        "seconds_per_image": float(np.mean([seconds for _, seconds in results])),
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    with open(args.out_dir / "scores.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["split", "type", "stem", "score_mm", "ng"])
        for sample, score in zip(validation + test, scores):
            writer.writerow(
                [sample.split, sample.defect_type, sample.stem, f"{score:.4f}", int(score > threshold)]
            )

    order = np.argsort(test_scores)
    missed = [i for i in order if defect[i] and test_scores[i] <= threshold]
    rejected = [i for i in order[::-1] if not defect[i] and test_scores[i] > threshold]
    for name, indices in (("FN", missed), ("FP", rejected)):
        for i in indices[: args.figures]:
            path = args.out_dir / f"{name}_{kinds[i]}_{test[i].stem}.png"
            save_figure(path, test[i], heats[i], threshold)

    print(json.dumps(metrics, indent=2))
    print(f"Đã lưu kết quả vào {args.out_dir}")


if __name__ == "__main__":
    main()
