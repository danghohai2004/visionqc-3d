"""Cổng kiểm tra cho khung hình có nhiều sản phẩm, dùng khung ghép từ mẫu tốt thật.

Mỗi mẫu tốt xuất hiện ở cả bốn hướng, và một lần kèm lỗi giả, trong các khung 3–6 sản
phẩm. Kết quả so với khi chính sản phẩm đó nằm một mình, cùng hướng và cùng cách ghép: chỉ
khác nhau ở chỗ có hay không có sản phẩm bên cạnh. Báo cáo ghi thêm độ lệch so với ảnh quét
gốc, gồm cả sai số do lấy mẫu lại khi ghép. Cần chạy evaluate_3d.py trước.

Ví dụ:
    python scripts/evaluate_frames.py --config configs/cable_gland.yaml
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import json  # noqa: E402
from collections import Counter  # noqa: E402
from functools import partial  # noqa: E402
from multiprocessing import get_context  # noqa: E402
from pathlib import Path  # noqa: E402
from tempfile import TemporaryDirectory  # noqa: E402
from typing import NamedTuple  # noqa: E402

import numpy as np  # noqa: E402
import tifffile  # noqa: E402
import yaml  # noqa: E402

from evaluate_3d import MODEL_NAME, output_dir  # noqa: E402
from inspect_dataset import DEFAULT_CONFIG, resolve_dataset_root  # noqa: E402
from visionqc import cpp_engine  # noqa: E402
from visionqc.baseline3d import Limits, read_scene  # noqa: E402
from visionqc.frames import compose_frame, pixel_pitch, turn_part  # noqa: E402
from visionqc.inspection import input_problem  # noqa: E402
from visionqc.mvtec3d import list_samples, load_xyz  # noqa: E402
from visionqc.synthetic import add_defect  # noqa: E402

CELLS, CELL, ALONE_CELL = (2, 3), 340, 420  # pixel; ô đủ rộng để hai sản phẩm luôn cách nhau hơn 5 mm
FAULTS = {"cut": (4.0, 0.0), "dent": (4.0, 1.0)}  # đường kính, độ sâu (mm)
PAIR_GAPS = (0, -20, -60)  # pixel; âm là đè lên nhau
MAX_SHIFT_MM, MAX_SCORE_GAP = 2.0, 0.02
SEED = 0


class Placement(NamedTuple):
    part: int
    turns: int
    fault: str = ""


def plan_frames(parts: int) -> list[list[Placement]]:
    """Xếp ngẫu nhiên mọi lượt đặt vào các khung 3–6 sản phẩm."""
    rng = np.random.default_rng(SEED)
    faults = list(FAULTS)
    todo = [Placement(part, turns) for part in range(parts) for turns in range(4)]
    todo += [Placement(p, int(rng.integers(4)), faults[p % len(faults)]) for p in range(parts)]
    todo = [todo[i] for i in rng.permutation(len(todo))]
    frames = []
    while todo:
        # Không để lại khung cuối dưới ba sản phẩm.
        sizes = [n for n in range(3, 7) if len(todo) - n == 0 or len(todo) - n >= 3]
        size = int(rng.choice(sizes))
        frames.append(todo[:size])
        todo = todo[size:]
    return frames


def _image(paths: list[Path], limits: Limits, placement: Placement) -> np.ndarray:
    xyz = load_xyz(paths[placement.part])
    if placement.fault:
        rng = np.random.default_rng((SEED, placement.part))
        xyz, _ = add_defect(xyz, placement.fault, *FAULTS[placement.fault], rng, limits)
    return xyz


def _write_frame(
    folder: Path, paths: list[Path], limits: Limits, pitch: float, job: tuple
) -> list:
    name, frame, cells, gap = job
    images = [_image(paths, limits, placement) for placement in frame]
    turns = [placement.turns for placement in frame]
    xyz, centres = compose_frame(images, cells, CELL, turns, gap, limits, pitch)
    tifffile.imwrite(folder / f"{name}.tiff", xyz, photometric="rgb")
    return centres


def _write_alone(
    folder: Path, paths: list[Path], limits: Limits, pitch: float, job: tuple
) -> None:
    i, placement = job
    image = _image(paths, limits, placement)
    alone, _ = compose_frame(
        [image], (1, 1), ALONE_CELL, [placement.turns], None, limits, pitch
    )
    for name, xyz in (("alone", alone), ("scan", turn_part(image, placement.turns))):
        tifffile.imwrite(folder / f"{name}{i}.tiff", xyz, photometric="rgb")


def judge(
    frames: list[list[Placement]],
    centres: list[list],
    found: list[list[dict]],
    alone: list[dict],
    pairs: list[list[dict]],
    limits: tuple[float, float],
    pixel_mm: float,
    max_held: int,
) -> dict:
    """Bốn điều kiện của cổng. ``alone`` theo thứ tự các lượt đặt, nối các khung lại."""
    if not frames:
        raise ValueError("Không có khung nào để chấm")
    wrong_count, shifts, gaps, changed = 0, [], [], []
    held, held_alone, alone = Counter(), 0, iter(alone)
    for frame, places, parts in zip(frames, centres, found):
        wrong_count += len(parts) != len(frame)
        for placement, centre in zip(frame, places):
            solo = next(alone)
            distance = [np.hypot(p["row"] - centre[0], p["col"] - centre[1]) for p in parts]
            here = parts[int(np.argmin(distance))] if parts else None
            shifts.append(min(distance, default=np.inf) * pixel_mm)
            if here is None:
                continue
            if not placement.fault:
                held[placement.turns] += here["verdict"] != "OK"
                held_alone += solo["verdict"] != "OK"
            if here["score"] is not None and solo["score"] is not None:
                gaps.append(abs(here["score"] - solo["score"]))
            if here["verdict"] != solo["verdict"]:
                margin = np.inf
                if here["score"] is not None and solo["score"] is not None:
                    margin = min(abs(solo["score"] - limit) for limit in limits)
                changed.append(
                    {**placement._asdict(), "alone": solo["verdict"], "frame": here["verdict"],
                     "reason": here["reason"], "to_limit_mm": float(margin)}
                )
    merged = [parts for parts in pairs if len(parts) == 1]
    merged_ok = sum(parts[0]["verdict"] == "OK" for parts in merged)
    spread = {q: float(np.quantile(gaps, q)) if gaps else 0.0 for q in (0.5, 0.95, 1.0)}
    held_mean = sum(held.values()) / 4
    return {
        "frames": len(frames),
        "placements": len(shifts),
        "frames_with_wrong_count": wrong_count,
        "largest_shift_mm": float(max(shifts)),
        "score_gap_mm": {"median": spread[0.5], "p95": spread[0.95], "max": spread[1.0]},
        "changed_verdicts": changed,
        "pairs": len(pairs),
        "pairs_merged": len(merged),
        "merged_and_ok": merged_ok,
        "held_by_direction": [held[turns] for turns in range(4)],
        "held_mean": held_mean,
        "held_mean_alone": held_alone / 4,
        "passed": {
            "separated": wrong_count == 0 and float(max(shifts)) <= MAX_SHIFT_MM,
            "same_score": spread[0.95] <= MAX_SCORE_GAP
            and all(change["to_limit_mm"] <= MAX_SCORE_GAP for change in changed),
            "touching": merged_ok == 0,
            "held": held_mean <= max_held,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--model-dir", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument(
        "--rehearse", type=int, default=0, metavar="N",
        help="thử script trên N mẫu train; không ghi kết quả, không đọc validation",
    )
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    limits = Limits(**config["inspection"])
    out = args.model_dir or output_dir(root, "cpp")
    metrics = json.loads((out / "metrics.json").read_text())
    threshold, review = metrics["threshold_mm"], metrics["review_mm"]
    samples = list_samples(root, "train" if args.rehearse else "validation")
    if args.rehearse:
        samples = samples[1 :: len(samples) // args.rehearse][: args.rehearse]
    scenes = [read_scene(load_xyz(sample.xyz_path), limits) for sample in samples]
    paths = [s.xyz_path for s, scene in zip(samples, scenes) if not input_problem(scene, limits)]

    pitch = pixel_pitch(load_xyz(paths[0]), limits)  # một camera cho mọi khung
    frames = plan_frames(len(paths))
    rng = np.random.default_rng(SEED)
    pairs = [
        ([Placement(i, int(rng.integers(4))), Placement((i + 1) % len(paths), int(rng.integers(4)))], gap)
        for i in range(len(paths)) for gap in PAIR_GAPS
    ]
    placements = [placement for frame in frames for placement in frame]
    with TemporaryDirectory(prefix="visionqc_") as name:
        folder = Path(name)
        jobs = [(f"frame{i}", frame, CELLS, None) for i, frame in enumerate(frames)]
        jobs += [(f"pair{i}", pair, (1, 2), gap) for i, (pair, gap) in enumerate(pairs)]
        with get_context("spawn").Pool(args.workers) as pool:
            centres = pool.map(partial(_write_frame, folder, paths, limits, pitch), jobs, chunksize=1)
            pool.map(partial(_write_alone, folder, paths, limits, pitch),
                     list(enumerate(placements)), chunksize=1)
        model = out / MODEL_NAME
        files = [folder / f"{job[0]}.tiff" for job in jobs]
        results = cpp_engine.inspect_frames(files, model, threshold, args.workers)
        alone, scans = (
            cpp_engine.inspect_files(
                [folder / f"{name}{i}.tiff" for i in range(len(placements))],
                model, threshold, args.workers,
            )
            for name in ("alone", "scan")
        )
    report = judge(
        frames, centres[: len(frames)], results[: len(frames)], alone, results[len(frames) :],
        (review, threshold), pitch, config["network"]["gate_max_held"],
    )
    resampled = [
        abs(a["score"] - b["score"])
        for a, b in zip(alone, scans)
        if a["score"] is not None and b["score"] is not None
    ]
    report["alone_to_scan_gap_mm"] = {
        "median": float(np.median(resampled)), "p95": float(np.quantile(resampled, 0.95)),
    }
    report["held_mean_scan"] = sum(
        scan["verdict"] != "OK" for scan, p in zip(scans, placements) if not p.fault
    ) / 4
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print("ĐẠT" if all(report["passed"].values()) else "KHÔNG ĐẠT")
    if not args.rehearse:
        (out / "frames_gate.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
