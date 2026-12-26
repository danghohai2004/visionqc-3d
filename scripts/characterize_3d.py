"""Đo khả năng thực tế của bộ kiểm tra bằng lỗi và sự cố giả trên mẫu validation.

Trả lời ba câu hỏi: lỗi nhỏ đến đâu thì bắt được, đo lại có ra cùng kết quả
không, và đầu vào bất thường có bị báo nhầm là OK không. Cần chạy
evaluate_3d.py trước để có ngưỡng.

Ví dụ:
    python scripts/characterize_3d.py
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import json  # noqa: E402
from collections import Counter  # noqa: E402
from multiprocessing import get_context  # noqa: E402
from pathlib import Path  # noqa: E402
from tempfile import TemporaryDirectory  # noqa: E402

import numpy as np  # noqa: E402
import tifffile  # noqa: E402
import yaml  # noqa: E402

from evaluate_3d import (  # noqa: E402
    MODEL_NAME,
    OUT_DIRS,
    build_templates,
    choose_references,
    output_dir,
    split_train,
)
from inspect_dataset import (  # noqa: E402
    DEFAULT_CONFIG,
    resolve_dataset_root,
)
from visionqc import cpp_engine  # noqa: E402
from visionqc.baseline3d import Limits, read_scene  # noqa: E402
from visionqc.evaluate import upper_bound  # noqa: E402
from visionqc.inspection import input_problem, inspect  # noqa: E402
from visionqc.mvtec3d import Sample, list_samples, load_xyz  # noqa: E402
from visionqc.synthetic import INPUT_PROBLEMS, add_defect, remeasure  # noqa: E402

SHAPES = (  # loại, độ sâu mm, đường kính mm
    *((kind, 1.0, d) for kind in ("dent", "bump") for d in (2.0, 3.0, 4.0, 6.0)),
    *(("cut", 0.0, d) for d in (2.0, 3.0, 4.0, 6.0)),
    ("dent", 0.5, 7.0),
    ("hollow", 1.0, 4.0),
    ("bulge", 1.0, 4.0),
    ("lost", 0.0, 4.0),
    ("lost", 0.0, 6.0),
)
UNSEEN_FROM = 120  # các mẫu train trước vị trí này đã dùng khi chọn cách đo
REPEAT_PARTS, REPEATS = 10, 5
BATCH = 16  # số ảnh giả mỗi lần gọi chương trình

_state: dict = {}


def _set_state(state: dict) -> None:
    _state.update(state)


def _scene(job: tuple) -> np.ndarray:
    path, seed, steps = job
    xyz, rng = load_xyz(path), np.random.default_rng(seed)
    for name, *values in steps:
        if name == "defect":
            xyz, _ = add_defect(xyz, *values, rng, _state["limits"])
        elif name == "remeasure":
            xyz = remeasure(xyz, np.random.default_rng(1000 + values[0]))
        else:
            xyz = INPUT_PROBLEMS[name](xyz, rng, _state["limits"])
    return xyz


def _run(jobs: list[tuple]) -> list[tuple[str, float | None]]:
    if "templates" in _state:
        results = [
            inspect(_scene(j), _state["templates"], _state["threshold"], _state["limits"])
            for j in jobs
        ]
        return [(result.verdict.value, result.score_mm) for result in results]
    with TemporaryDirectory(prefix="visionqc_") as folder:
        paths = [Path(folder) / f"{i}.tiff" for i in range(len(jobs))]
        for path, job in zip(paths, jobs):
            tifffile.imwrite(path, _scene(job), photometric="rgb")
        rows = cpp_engine.inspect_files(paths, _state["model"], _state["threshold"], 1)
        return [(row["verdict"], row["score"]) for row in rows]


def unseen_parts(train: list[Sample], references: int) -> list[Sample]:
    """Mẫu tốt của train chưa dùng để chọn cách đo và không làm mẫu tham chiếu."""
    chosen, _ = split_train(train, references)
    return [sample for sample in train[UNSEEN_FROM:] if sample not in chosen][::2]


def caught_on_ok_parts(untouched: list[str], verdicts: list[str]) -> list[int]:
    """Số lỗi bắt được và số lỗi, chỉ tính trên mẫu ra OK khi chưa có lỗi."""
    judged = [verdict for clean, verdict in zip(untouched, verdicts, strict=True) if clean == "OK"]
    return [sum(verdict != "OK" for verdict in judged), len(judged)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument(
        "--engine", choices=OUT_DIRS, default="cpp", help="cpp: chương trình triển khai"
    )
    parser.add_argument(
        "--parts", choices=("validation", "train"), default="validation",
        help="nhóm mẫu tốt để đặt lỗi giả; train: xem unseen_parts",
    )
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    args.out_dir = args.out_dir or output_dir(root, args.engine)
    metrics_path = args.out_dir / "metrics.json"
    if not metrics_path.exists():
        raise SystemExit(f"Chưa có {metrics_path}; hãy chạy scripts/evaluate_3d.py trước.")
    threshold = json.loads(metrics_path.read_text())["threshold_mm"]
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    limits = Limits(**config["inspection"])
    samples = list_samples(root, args.parts)
    if args.parts == "train":
        samples = unseen_parts(samples, config["baseline3d"]["templates"])
    # Mẫu vốn không đo được thì không nói lên gì về khả năng thấy lỗi.
    paths = [
        sample.xyz_path
        for sample in samples
        if not input_problem(read_scene(load_xyz(sample.xyz_path), limits), limits)
    ]

    jobs = [(path, 0, []) for path in paths]  # chính các mẫu đó khi chưa có lỗi
    keys: list[tuple] = [("untouched", None, None)] * len(paths)
    for kind, depth, diameter in SHAPES:
        for seed, path in enumerate(paths):
            keys.append(("detect", kind, depth, diameter))
            jobs.append((path, seed, [("defect", kind, diameter, depth)]))
    for problem in INPUT_PROBLEMS:
        for seed, path in enumerate(paths):
            keys.append(("problem", problem, None))
            jobs.append((path, seed, [(problem,)]))
    for state, defect in (("good", []), ("cut 4 mm", [("defect", "cut", 4.0, 0.0)])):
        for part, path in enumerate(paths[:: max(1, len(paths) // REPEAT_PARTS)][:REPEAT_PARTS]):
            for repeat in range(REPEATS):
                keys.append(("repeat", state, part))
                jobs.append((path, part, [*defect, ("remeasure", repeat)]))

    state = {"threshold": threshold, "limits": limits}
    if args.engine == "python":
        references, _ = choose_references(
            list_samples(root, "train"), config["baseline3d"]["templates"], limits, args.workers
        )
        state["templates"] = build_templates(references, args.workers, limits)
    else:
        state["model"] = args.out_dir / MODEL_NAME
    batches = [jobs[i : i + BATCH] for i in range(0, len(jobs), BATCH)]
    with get_context("spawn").Pool(args.workers, _set_state, (state,)) as pool:
        results = [row for batch in pool.map(_run, batches, chunksize=1) for row in batch]
    grouped: dict[tuple, list] = {}
    for key, result in zip(keys, results):
        grouped.setdefault(key, []).append(result)

    report: dict = {"threshold_mm": threshold, "detection": [], "input_problems": {}, "repeatability": {}}
    clean = [verdict for verdict, _ in grouped["untouched", None, None]]
    untouched = Counter(clean)
    report["untouched"] = dict(untouched)
    print(f"Ngưỡng {threshold:.3f} mm\n\nMẫu tốt khi chưa tạo lỗi: {dict(untouched)}")
    print("\nTỉ lệ phát hiện theo kích thước lỗi (cận dưới 95%):")
    for kind, depth, diameter in SHAPES:
        verdicts = [verdict for verdict, _ in grouped["detect", kind, depth, diameter]]
        missed = verdicts.count("OK")
        entry = {
            "kind": kind,
            "depth_mm": depth or None,
            "diameter_mm": diameter,
            "detected": 1 - missed / len(verdicts),
            "detected_lower_95": 1 - upper_bound(missed, len(verdicts)),
            "detected_on_ok_parts": caught_on_ok_parts(clean, verdicts),
        }
        report["detection"].append(entry)
        print(
            f"  {kind:6s} {depth:.1f} mm Ø{diameter:.0f} mm: {entry['detected']:5.0%}"
            f"  (≥ {entry['detected_lower_95']:.0%})"
        )

    print("\nĐầu vào bất thường:")
    for problem in INPUT_PROBLEMS:
        counts = Counter(verdict for verdict, _ in grouped["problem", problem, None])
        report["input_problems"][problem] = dict(counts)
        print(f"  {problem}: {dict(counts)}")

    print("\nĐo lại cùng một sản phẩm:")
    for state in ("good", "cut 4 mm"):
        groups = [value for key, value in grouped.items() if key[:2] == ("repeat", state)]
        spread = [np.std([score for _, score in g if score is not None], ddof=1) for g in groups]
        changed = sum(len({verdict for verdict, _ in g}) > 1 for g in groups)
        report["repeatability"][state] = {
            "score_sd_mm": float(np.sqrt(np.mean(np.square(spread)))),
            "parts_with_changing_verdict": changed,
            "parts": len(groups),
        }
        print(
            f"  {state}: độ lệch chuẩn {report['repeatability'][state]['score_sd_mm']:.3f} mm,"
            f" {changed}/{len(groups)} sản phẩm đổi kết luận"
        )

    suffix = "" if args.parts == "validation" else f"_{args.parts}"
    path = args.out_dir / f"characterization{suffix}.json"
    path.write_text(json.dumps(report, indent=2))
    print(f"\nĐã lưu {path}")


if __name__ == "__main__":
    main()
