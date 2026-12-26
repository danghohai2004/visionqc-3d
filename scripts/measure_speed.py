"""Đo thời gian kiểm tra khung sáu sản phẩm.

Cần chạy evaluate_3d.py trước. Đừng chạy việc gì khác trong lúc đo.

Ví dụ:
    python scripts/measure_speed.py --config configs/cable_gland.yaml
    python scripts/measure_speed.py --config configs/cable_gland.yaml --model-dir results/cable_gland/with_network --colour
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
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
    parser.add_argument("--colour", action="store_true", help="kèm ảnh màu, cho mô hình có mạng")
    args = parser.parse_args()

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


if __name__ == "__main__":
    main()
