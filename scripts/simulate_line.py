"""Dây chuyền giả: cứ vài giây ghép một khung sáu sản phẩm từ ảnh có sẵn, rồi in ra tên file.

Thay cho máy quét và bộ cảm biến kích chụp khi thử màn hình trạm (station.py). Phần lớn là hàng
tốt, giống dây chuyền thật. Lỗi chỉ lấy từ nửa mà mạng của mô hình tương ứng chưa học. Khung được
ghép, không phải ảnh băng chuyền; 21 con tốt của bộ ảnh thi được dùng lại nhiều lần với góc xoay
khác nhau. Sự thật về từng con nằm trong truth.csv, màn hình trạm không đọc file này.

Ví dụ:
    python scripts/simulate_line.py | python scripts/station.py --multi \\
        --model results/cable_gland/network/half_A/model.yml.gz --rgb-dir results/line
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image

from inspect_dataset import PROJECT_ROOT
from make_demo import sources
from measure_speed import CELL, CELLS
from visionqc.frames import compose_frame, paint_frame
from visionqc.mvtec3d import load_rgb, load_xyz

PARTS = CELLS[0] * CELLS[1]


def plan(
    names: dict[str, list[str]], frames: int, share: float, seed: int
) -> list[list[tuple[str, str, int]]]:
    """Mỗi khung là các (loại, tên ảnh, số góc vuông để xoay); ``share`` là tỉ lệ hàng lỗi."""
    rng = np.random.default_rng(seed)
    bad = sorted(set(names) - {"good"})
    result = []
    for _ in range(frames):
        kinds = [str(rng.choice(bad)) if rng.random() < share else "good" for _ in range(PARTS)]
        result.append([(kind, str(rng.choice(names[kind])), int(rng.integers(4))) for kind in kinds])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--config", default="cable_gland.yaml", help="tên file trong configs/")
    parser.add_argument("--half", choices=["A", "B", "none"], default="A", help="none: chỉ đo hình dạng")
    parser.add_argument("--frames", type=int, default=20)
    parser.add_argument("--every", type=float, default=5.0, help="giây giữa hai khung")
    parser.add_argument("--share", type=float, default=0.1, help="tỉ lệ hàng lỗi")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "results/line")
    args = parser.parse_args()

    root, names, _, limits = sources(args.config, None if args.half == "none" else args.half)
    args.out.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    with (args.out / "truth.csv").open("w", newline="", encoding="utf-8") as file:
        truth = csv.writer(file)
        truth.writerow(["file", "row", "col", "kind", "source"])
        for index, scene in enumerate(plan(names, args.frames, args.share, args.seed)):
            xyz, colour = (
                [load(root / "test" / kind / folder / f"{stem}{end}") for kind, stem, _ in scene]
                for load, folder, end in ((load_xyz, "xyz", ".tiff"), (load_rgb, "rgb", ".png"))
            )
            turns = [turn for _, _, turn in scene]
            frame, centres = compose_frame(xyz, CELLS, CELL, turns, limits=limits)
            path = args.out / f"frame{index:03}.tiff"
            Image.fromarray(paint_frame(xyz, colour, CELLS, CELL, turns, limits=limits)).save(
                path.with_suffix(".png")
            )
            tifffile.imwrite(path, frame, photometric="rgb")
            for (kind, stem, _), (row, col) in zip(scene, centres):
                truth.writerow([path.name, round(row), round(col), kind, stem])
            file.flush()
            time.sleep(max(0.0, start + index * args.every - time.monotonic()))
            print(path, flush=True)
    print("Dây chuyền giả đã hết khung.", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, BrokenPipeError):  # người xem dừng trạm
        sys.exit(1)
