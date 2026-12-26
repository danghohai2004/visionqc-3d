"""Đánh giá bộ kiểm tra 3D: mẫu tham chiếu và ngưỡng từ mẫu tốt, đánh giá trên test.

Ví dụ:
    python scripts/evaluate_3d.py
    python scripts/evaluate_3d.py --workers 4 --figures 0
    python scripts/evaluate_3d.py --engine python   # bản tham chiếu
"""

from __future__ import annotations

import os

# Mỗi tiến trình con dùng 1 luồng; phải đặt trước khi import numpy/open3d.
os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
from collections import Counter  # noqa: E402
from functools import partial  # noqa: E402
from multiprocessing import get_context  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from inspect_dataset import (  # noqa: E402  (cũng thêm src/ vào sys.path)
    DEFAULT_CONFIG,
    DEFAULT_OUT_DIR,
    resolve_dataset_root,
)
from visionqc import cpp_engine  # noqa: E402
from visionqc.baseline3d import (  # noqa: E402
    NEAREST_TEMPLATES,
    Limits,
    Template,
    make_template,
    read_scene,
)
from visionqc.evaluate import (  # noqa: E402
    auroc,
    confusion,
    review_limits,
    threshold_from_good,
    upper_bound,
)
from visionqc.inspection import Verdict, input_problem, inspect  # noqa: E402
from visionqc.mvtec3d import (  # noqa: E402
    Sample,
    binary_mask,
    list_samples,
    load_gt,
    load_rgb,
    load_xyz,
)

OUT_DIRS = {"cpp": "inspector_cpp", "python": "baseline3d"}
MODEL_NAME = "model.yml.gz"
_NO_THRESHOLD = 1e9  # chỉ lấy điểm số, chưa kết luận

_templates: list[Template] = []


def output_dir(root: Path, engine: str) -> Path:
    """Mỗi sản phẩm và mỗi bản một thư mục, để lần chạy này không đè lần khác."""
    return DEFAULT_OUT_DIR / root.name / OUT_DIRS[engine]


def _set_templates(templates: list[Template]) -> None:
    _templates[:] = templates


def _template_of(limits: Limits, sample: Sample) -> Template:
    return make_template(load_xyz(sample.xyz_path), limits)


def split_train(train: list[Sample], count: int) -> tuple[list[Sample], list[Sample]]:
    """Chia đều train thành mẫu tham chiếu và phần còn lại để chọn ngưỡng."""
    chosen = set(np.linspace(0, len(train) - 1, min(count, len(train))).astype(int))
    return (
        [sample for i, sample in enumerate(train) if i in chosen],
        [sample for i, sample in enumerate(train) if i not in chosen],
    )


def split_held_out(held_out: list[Sample]) -> tuple[list[Sample], list[Sample]]:
    """Chia phần còn lại của train: 3/5 để huấn luyện mạng, 2/5 để chỉnh ngưỡng."""
    ordered = sorted(held_out, key=lambda sample: sample.stem)
    return (
        [sample for i, sample in enumerate(ordered) if i % 5 < 3],
        [sample for i, sample in enumerate(ordered) if i % 5 >= 3],
    )


def calibrate(
    scores: dict[Sample, float | None], reject_keep: float, review_share: float | None
) -> dict[str, float | int | None]:
    """Hai ngưỡng từ điểm của mẫu tốt trong train không làm tham chiếu.

    Ngưỡng NG lấy từ mọi mẫu, ngưỡng xem lại chỉ từ nhóm chỉnh. Mẫu của split khác bị bỏ
    qua, để validation còn dùng được làm nhóm kiểm tra. Điểm None là mẫu không đo được.
    ``other_*`` đếm trên các mẫu không dùng để đặt ngưỡng xem.
    """
    train = [sample for sample in scores if sample.split == "train"]
    _, tune = split_held_out(train)  # chia trước khi bỏ mẫu, để nhóm không bị xô lệch
    measured = [scores[sample] for sample in train if scores[sample] is not None]
    tuning = np.array([scores[sample] for sample in tune if scores[sample] is not None])
    if not len(tuning):
        raise ValueError("Không có mẫu tốt nào đo được trong nhóm chỉnh ngưỡng")
    threshold = threshold_from_good(measured, reject_keep)
    review = None
    if review_share is not None:
        review = min(review_limits([tuning], review_share)[0], threshold)
    accept = threshold if review is None else review
    seen = set(tune)
    other = [score for sample, score in scores.items() if sample not in seen and score is not None]
    return {
        "threshold_mm": threshold,
        "review_mm": review,
        "tuning_held": int((tuning > accept).sum()),
        "tuning_parts": len(tuning),
        "other_held": sum(score > accept for score in other),
        "other_parts": len(other),
    }


def build_templates(samples: list[Sample], workers: int, limits: Limits) -> list[Template]:
    with get_context("spawn").Pool(workers) as pool:
        return pool.map(partial(_template_of, limits), samples)


def _is_usable(limits: Limits, sample: Sample) -> bool:
    return input_problem(read_scene(load_xyz(sample.xyz_path), limits), limits) is None


def choose_references(
    train: list[Sample], count: int, limits: Limits, workers: int
) -> tuple[list[Sample], list[Sample]]:
    """Như split_train, nhưng ảnh không đo được thì không làm mẫu tham chiếu.

    Ảnh bị loại vào phần còn lại, để vẫn được đếm là mẫu tốt không đo được.
    """
    references, held_out = split_train(train, count)
    with get_context("spawn").Pool(workers) as pool:
        usable = pool.map(partial(_is_usable, limits), references)
    rejected = [sample for sample, ok in zip(references, usable) if not ok]
    return [s for s, ok in zip(references, usable) if ok], held_out + rejected


def _measure(limits: Limits, sample: Sample) -> dict:
    """Đo một mẫu, chưa so ngưỡng. Chỉ giữ bản đồ của test để tiết kiệm bộ nhớ."""
    result = inspect(load_xyz(sample.xyz_path), _templates, np.inf, limits)
    keep_heat = sample.split == "test" and result.heat is not None
    return {
        "score": result.score_mm,
        "reason": result.reason,
        "heat": result.heat.astype(np.float32) if keep_heat else None,
    }


def _measure_all(
    engine: str,
    references: list[Sample],
    samples: list[Sample],
    model: Path,
    workers: int,
    limits: Limits,
) -> list[dict]:
    if engine == "python":
        templates = build_templates(references, workers, limits)
        with get_context("spawn").Pool(workers, _set_templates, (templates,)) as pool:
            return pool.map(partial(_measure, limits), samples, chunksize=1)
    cpp_engine.build_model(
        model, [s.xyz_path for s in references], NEAREST_TEMPLATES, limits=limits
    )
    measured = []
    for is_test in (False, True):  # chỉ test mới cần bản đồ sai lệch
        paths = [s.xyz_path for s in samples if (s.split == "test") == is_test]
        measured += cpp_engine.inspect_files(paths, model, _NO_THRESHOLD, workers, is_test)
    return measured


def _peak_on_defect(heat: np.ndarray, gt: np.ndarray, margin: int = 8) -> bool:
    """Điểm nóng nhất có nằm trong (hoặc sát) vùng lỗi thật không."""
    row, col = np.unravel_index(heat.argmax(), heat.shape)
    window = gt[max(row - margin, 0) : row + margin + 1, max(col - margin, 0) : col + margin + 1]
    return bool(window.any())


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
    parser.add_argument(
        "--engine", choices=OUT_DIRS, default="cpp", help="cpp: chương trình triển khai"
    )
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument(
        "--figures", type=int, default=6, help="Số ảnh tệ nhất cần lưu: FN là lỗi ra OK, FP là hàng tốt không ra OK"
    )
    parser.add_argument(
        "--skip-test", action="store_true", help="chỉ tạo mô hình và ngưỡng, không đọc test"
    )
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    args.out_dir = args.out_dir or output_dir(root, args.engine)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    limits = Limits(**config["inspection"])

    references, held_out = choose_references(
        list_samples(root, "train"), config["baseline3d"]["templates"], limits, args.workers
    )
    calibration = held_out + list_samples(root, "validation")  # validation: chỉ đo, không chọn
    test = [] if args.skip_test else list_samples(root, "test")
    samples = calibration + test  # test đứng cuối, _measure_all giữ thứ tự này
    model = args.out_dir / MODEL_NAME
    measured = _measure_all(args.engine, references, samples, model, args.workers, limits)

    good = {sample: m["score"] for sample, m in zip(calibration, measured)}
    held_out_scores = [good[sample] for sample in held_out if good[sample] is not None]
    if not held_out_scores:
        reasons = Counter(m["reason"] for m in measured[: len(held_out)])
        raise SystemExit(f"Không đo được mẫu tốt nào, chưa đặt được ngưỡng: {dict(reasons)}")
    limit = calibrate(
        good,
        config["threshold"]["reject_keep"],
        config["threshold"]["review_share"] if args.engine == "cpp" else None,
    )
    threshold = limit["threshold_mm"]
    accept = limit["review_mm"] or threshold  # lệch quá mức này thì không ra OK
    if args.engine == "cpp":  # mô hình giao đi phải kèm ngưỡng
        cpp_engine.build_model(
            model,
            [s.xyz_path for s in references],
            NEAREST_TEMPLATES,
            threshold,
            limits,
            limit["review_mm"],
        )

    if args.skip_test:
        (args.out_dir / "metrics.json").write_text(json.dumps(limit))
        print(f"{limit} từ {len(held_out_scores)}/{len(held_out)} mẫu tốt")
        return

    records = [(s, m) for s, m in zip(test, measured[len(calibration) :]) if m["heat"] is not None]
    kinds = np.array([sample.defect_type for sample, _ in records])
    scores = np.array([m["score"] for _, m in records])
    heats = np.stack([m["heat"] for _, m in records])
    masks = np.stack([binary_mask(load_gt(sample.gt_path)) for sample, _ in records])
    defect = kinds != "good"
    missed_count = int((scores[defect] <= accept).sum())
    held_count = int((scores[~defect] > accept).sum())
    rejected_count = int((scores[~defect] > threshold).sum())
    unmeasurable = [
        f"{s.split}/{s.defect_type}/{s.stem}: {m['reason']}"
        for s, m in zip(samples, measured)
        if m["score"] is None
    ]
    metrics = {
        "engine": args.engine,
        "templates": len(references),
        "calibration_parts": len(held_out_scores),
        **limit,
        "image_auroc": auroc(scores[defect], scores[~defect]),
        "pixel_auroc": auroc(heats[masks], heats[~masks]),
        "peak_on_defect": float(
            np.mean([_peak_on_defect(h, g) for h, g in zip(heats[defect], masks[defect])])
        ),
        "defects": int(defect.sum()),
        "missed": missed_count,  # lỗi ra OK, không ai nhìn lại
        "missed_rate_upper_95": upper_bound(missed_count, int(defect.sum())),
        "good_parts": int((~defect).sum()),
        "good_held": held_count,  # hàng tốt không ra OK, gồm cả phần bị loại
        "good_rejected": rejected_count,
        "good_rejected_rate_upper_95": upper_bound(rejected_count, int((~defect).sum())),
        "unmeasurable": unmeasurable,
        "per_defect": {
            str(kind): {
                "auroc": auroc(scores[kinds == kind], scores[~defect]),
                "missed": int((scores[kinds == kind] <= accept).sum()),
                "total": int((kinds == kind).sum()),
            }
            for kind in np.unique(kinds[defect])
        },
        "threshold_tradeoff": [  # nếu chỉ dùng một ngưỡng
            {
                "good_keep": level,
                "threshold_mm": (value := threshold_from_good(held_out_scores, level)),
                "missed": confusion(scores, defect, value)["FN"],
                "false_reject": confusion(scores, defect, value)["FP"],
            }
            for level in (0.90, 0.95, 0.98, 0.99, 1.0)
        ],
    }

    (args.out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    with open(args.out_dir / "scores.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["split", "type", "stem", "verdict", "reason", "score_mm"])
        for s, m in zip(samples, measured):
            if m["score"] is None:
                row = [Verdict.UNMEASURABLE.value, m["reason"], ""]
            elif m["score"] > threshold:
                row = [Verdict.NG.value, "deviation", f"{m['score']:.4f}"]
            elif m["score"] > accept:
                row = [Verdict.REVIEW.value, "near_limit", f"{m['score']:.4f}"]
            else:
                row = [Verdict.OK.value, "", f"{m['score']:.4f}"]
            writer.writerow([s.split, s.defect_type, s.stem, *row])

    for old in [*args.out_dir.glob("FN_*.png"), *args.out_dir.glob("FP_*.png")]:
        old.unlink()  # ảnh của lần chạy trước không còn khớp với số liệu mới
    order = np.argsort(scores)
    missed = [i for i in order if defect[i] and scores[i] <= accept]
    rejected = [i for i in order[::-1] if not defect[i] and scores[i] > accept]
    for name, indices in (("FN", missed), ("FP", rejected)):
        for i in indices[: args.figures]:
            sample = records[i][0]
            path = args.out_dir / f"{name}_{kinds[i]}_{sample.stem}.png"
            save_figure(path, sample, heats[i], threshold)

    print(json.dumps(metrics, indent=2))
    print(f"Đã lưu kết quả vào {args.out_dir}")


if __name__ == "__main__":
    main()
