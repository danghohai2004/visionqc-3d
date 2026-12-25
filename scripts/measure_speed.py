"""Đo thời gian kiểm tra khung sáu sản phẩm, và quyết định có nhận một cách đo nhanh hơn không.

Cần chạy evaluate_3d.py --skip-test trước; để so sánh thì chạy cả characterize_3d.py --parts train,
với cùng --out-dir. Đừng chạy việc gì khác trong lúc đo.

Ví dụ:
    python scripts/measure_speed.py --config configs/cable_gland.yaml --model-dir results/cable_gland/method3
    python scripts/measure_speed.py --config configs/cable_gland.yaml --model-dir results/cable_gland/method4 \\
        --before results/cable_gland/method3 --target 2.0
    python scripts/measure_speed.py --config configs/cable_gland.yaml --model-dir results/cable_gland/with_network --colour
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import tifffile
import yaml
from PIL import Image

from evaluate_3d import MODEL_NAME, output_dir
from inspect_dataset import DEFAULT_CONFIG, resolve_dataset_root
from visionqc.baseline3d import Limits
from visionqc.cpp_engine import BINARY
from visionqc.frames import compose_frame, paint_frame
from visionqc.mvtec3d import list_samples, load_rgb, load_xyz

PARTS, TURNS = (5, 35, 65, 95, 125, 155), (0, 1, 2, 3, 0, 1)  # vị trí trong train; số góc vuông
CELLS, CELL = (2, 3), 340
RUNS = 5
MAX_CATCH_DROP, MAX_HELD_RISE = 2, 3  # điểm phần trăm, chốt trước khi đo
MIN_FASTER = Fraction(3, 10)  # chậm hơn mức giây đề ra thì phải nhanh hơn bản cũ ít nhất chừng này


def _catch_rate(run: dict) -> Fraction:
    """Tỉ lệ lỗi giả không ra OK, trung bình mọi loại; tính bằng số đếm để không sai vì làm tròn."""
    parts = sum(run["untouched"].values())
    caught = sum(round(entry["detected"] * parts) for entry in run["detection"])
    return Fraction(caught, parts * len(run["detection"]))


def speed_gate(before: dict, after: dict, target_s: float) -> dict[str, bool]:
    """So bản mới với bản cũ. Mỗi bản dùng ngưỡng lấy từ chính nó, theo cùng một quy tắc."""
    if before["other_parts"] != after["other_parts"]:
        raise ValueError("Hai bản không đo trên cùng các mẫu tốt")
    shapes = [
        ([(d["kind"], d.get("depth_mm"), d.get("diameter_mm")) for d in run["detection"]],
         sum(run["untouched"].values()))
        for run in (before, after)
    ]
    if shapes[0] != shapes[1]:
        raise ValueError("Hai bản không đo trên cùng các lỗi giả")
    seconds = [Fraction(str(run["seconds"])) for run in (before, after)]
    rise = Fraction(after["other_held"] - before["other_held"], before["other_parts"])
    passed = {
        "fast": after["seconds"] <= target_s,
        "catches": 100 * (_catch_rate(before) - _catch_rate(after)) <= MAX_CATCH_DROP,
        "good": 100 * rise <= MAX_HELD_RISE,
        "problems": all(set(counts) == {"UNMEASURABLE"} for counts in after["input_problems"].values()),
    }
    quick = passed["fast"] or seconds[1] <= seconds[0] * (1 - MIN_FASTER)
    passed["accepted"] = quick and passed["catches"] and passed["good"] and passed["problems"]
    return passed


def load_run(folder: Path) -> dict:
    """Gộp số đo của một bản từ ba script."""
    names = ("metrics.json", "characterization_train.json", "speed.json")
    run: dict = {}
    for name in names:
        run |= json.loads((folder / name).read_text())
    return run


def environment(cores: int | None = None) -> dict[str, str]:
    """Biến môi trường cho chương trình; mặc định dùng mọi nhân."""
    kept = {name: value for name, value in os.environ.items() if name != "OMP_NUM_THREADS"}
    return kept if cores is None else {**kept, "OMP_NUM_THREADS": str(cores)}


def _seconds(
    model: Path, frame: Path, folder: Path, runs: int, cores: int | None, colour: bool
) -> list[float]:
    """Thời gian do chính chương trình ghi, không tính nạp mô hình."""
    log = folder / f"log_{cores}.csv"
    command = [BINARY, "inspect", "--model", model, "--multi", "--log", log, frame]
    if colour:
        command += ["--rgb-dir", frame.parent]
    for _ in range(runs):
        done = subprocess.run(
            list(map(str, command)), env=environment(cores), capture_output=True, text=True
        )
        if done.returncode not in (0, 1, 2):
            raise RuntimeError(f"Chương trình C++ thoát với mã {done.returncode}:\n{done.stdout}{done.stderr}")
    with log.open(newline="", encoding="utf-8") as file:
        every = list(csv.DictReader(file))
    if len(every) != runs * len(PARTS) or (colour and not all(row["appearance"] for row in every)):
        raise RuntimeError(f"Có sản phẩm không được đo đầy đủ: {[row['reason'] for row in every]}")
    rows = [row for row in every if row["part"] == "1"]
    if len(rows) != runs:
        raise RuntimeError(f"Cần {runs} lần đo, log có {len(rows)}")
    return [float(row["seconds"]) for row in rows]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--model-dir", type=Path, default=None)
    parser.add_argument("--before", type=Path, default=None, help="thư mục số đo của bản cũ, để so sánh")
    parser.add_argument("--target", type=float, default=None, help="mức giây cần đạt, dùng kèm --before")
    parser.add_argument("--colour", action="store_true", help="kèm ảnh màu, cho mô hình có mạng")
    args = parser.parse_args()
    if (args.before is None) != (args.target is None):
        parser.error("--before và --target phải đi cùng nhau")

    root = resolve_dataset_root(args)
    out = args.model_dir or output_dir(root, "cpp")
    limits = Limits(**yaml.safe_load(args.config.read_text(encoding="utf-8"))["inspection"])
    train = list_samples(root, "train")
    with TemporaryDirectory(prefix="visionqc_") as name:
        images = [load_xyz(train[i].xyz_path) for i in PARTS]
        frame, _ = compose_frame(images, CELLS, CELL, TURNS, limits=limits)
        path = Path(name) / "six.tiff"
        tifffile.imwrite(path, frame, photometric="rgb")
        if args.colour:
            colours = [load_rgb(train[i].rgb_path) for i in PARTS]
            painted = paint_frame(images, colours, CELLS, CELL, TURNS, limits=limits)
            Image.fromarray(painted).save(path.with_suffix(".png"))
        runs = _seconds(out / MODEL_NAME, path, Path(name), RUNS, None, args.colour)
        [one_core] = _seconds(out / MODEL_NAME, path, Path(name), 1, 1, args.colour)
    speed = {"seconds": float(np.median(runs)), "runs": runs, "one_core": one_core}
    (out / "speed.json").write_text(json.dumps(speed))
    print(f"Sáu sản phẩm: {speed['seconds']:.2f} s {runs}; một nhân {one_core:.2f} s")
    if args.before is None:
        return

    before, after = load_run(args.before), load_run(out)
    result = speed_gate(before, after, args.target)
    report = {
        "seconds": [before["seconds"], after["seconds"]],
        "one_core": [before["one_core"], after["one_core"]],
        "catch_rate": [float(_catch_rate(run)) for run in (before, after)],
        "caught_on_ok_parts": [
            [sum(values) for values in zip(*(d["detected_on_ok_parts"] for d in run["detection"]))]
            for run in (before, after)
        ],
        "other_held": [before["other_held"], after["other_held"]],
        "other_parts": after["other_parts"],
        "passed": result,
    }
    (out / "speed_gate.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print("NHẬN" if result["accepted"] else "KHÔNG NHẬN")


if __name__ == "__main__":
    main()
