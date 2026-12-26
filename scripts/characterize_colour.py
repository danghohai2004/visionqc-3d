"""Đo xem ảnh màu giúp bắt vết lõm và cục lồi nhỏ được bao nhiêu, so với chỉ đo hình dạng.

Mỗi lỗi giả trên mẫu validation được kiểm tra ba lần: chỉ đo hình dạng; mô hình có mạng với ảnh màu
giữ nguyên, như khi camera không thấy gì; và mô hình đó với ảnh màu được tô lại sáng tối theo vết
lõm. Cần chạy evaluate_3d.py và train_network.py final trước.

Ví dụ:
    python scripts/characterize_colour.py --config configs/cable_gland.yaml
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Sequence
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import tifffile
import yaml
from PIL import Image

from characterize_3d import caught_on_ok_parts
from evaluate_3d import MODEL_NAME, output_dir
from inspect_dataset import DEFAULT_CONFIG, resolve_dataset_root
from visionqc import cpp_engine
from visionqc.baseline3d import Limits, read_scene
from visionqc.inspection import input_problem
from visionqc.mvtec3d import list_samples, load_rgb, load_xyz
from visionqc.synthetic import add_defect, shade

SMOOTH = ("hollow", "bulge")  # chỏm cầu, giống vết lõm thật hơn thành đứng của dent và bump
SHAPES = tuple(  # loại, độ sâu mm, đường kính mm
    (kind, 1.0, diameter) for kind in ("dent", "bump", *SMOOTH) for diameter in (2.0, 3.0, 4.0, 6.0)
)
WAYS = {"shape": None, "unchanged": "unchanged", "shaded": "shaded"}  # cách kiểm tra: thư mục ảnh màu


def make_images(folder: Path, limits: Limits, job: tuple) -> None:
    """Ghi ảnh 3D có lỗi và hai ảnh màu của nó; ``shape`` trống thì chép lại mẫu gốc."""
    index, xyz_path, rgb_path, seed, shape = job
    xyz, rgb = load_xyz(xyz_path), load_rgb(rgb_path)
    after = xyz
    if shape is not None:
        kind, depth, diameter = shape
        after, _ = add_defect(xyz, kind, diameter, depth, np.random.default_rng(seed), limits)
    pictures = {"unchanged": rgb, "shaded": shade(rgb, xyz, after, limits)}
    for name in ("xyz", *pictures):
        (folder / name).mkdir(parents=True, exist_ok=True)
    tifffile.imwrite(folder / "xyz" / f"{index:04}.tiff", after, photometric="rgb")
    for name, picture in pictures.items():
        Image.fromarray(picture).save(folder / name / f"{index:04}.png")


def summarise(clean: list[str], verdicts: dict[tuple, list[str]]) -> dict:
    """Số lỗi không ra OK và số lỗi, chỉ tính trên mẫu ra OK khi chưa có lỗi."""
    caught = {shape: caught_on_ok_parts(clean, found) for shape, found in verdicts.items()}

    def total(shapes: Sequence[tuple]) -> list[int]:
        return [sum(values) for values in zip(*(caught[shape] for shape in shapes))]

    return {
        "held_without_defect": sum(verdict != "OK" for verdict in clean),
        "caught": total(list(caught)),
        "smooth": total([shape for shape in caught if shape[0] in SMOOTH]),
        "shapes": [
            {"kind": kind, "depth_mm": depth, "diameter_mm": diameter, "caught": caught[kind, depth, diameter]}
            for kind, depth, diameter in caught
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    limits = Limits(**yaml.safe_load(args.config.read_text(encoding="utf-8"))["inspection"])
    shape_only = output_dir(root, "cpp")
    with_network = shape_only.parent / "with_network"
    models = {
        name: (shape_only, "metrics.json") if colour is None else (with_network, "network.json")
        for name, colour in WAYS.items()
    }
    parts = [
        sample
        for sample in list_samples(root, "validation")
        if not input_problem(read_scene(load_xyz(sample.xyz_path), limits), limits)
    ]
    # Lượt đầu là chính các mẫu đó khi chưa có lỗi. Hạt giống như characterize_3d.py.
    jobs = [
        (len(parts) * turn + seed, sample.xyz_path, sample.rgb_path, seed, shape)
        for turn, shape in enumerate((None, *SHAPES))
        for seed, sample in enumerate(parts)
    ]
    report: dict = {"parts": len(parts)}
    with TemporaryDirectory(prefix="visionqc_") as name:
        folder = Path(name)
        with get_context("spawn").Pool(args.workers) as pool:
            pool.map(partial(make_images, folder, limits), jobs)
        paths = sorted((folder / "xyz").iterdir())
        for way, colour in WAYS.items():
            model, numbers = models[way]
            found = cpp_engine.inspect_files(
                paths,
                model / MODEL_NAME,
                json.loads((model / numbers).read_text())["threshold_mm"],
                args.workers,
                rgb_paths=colour and [folder / colour / f"{path.stem}.png" for path in paths],
            )
            verdicts = [row["verdict"] for row in found]
            turns = [verdicts[i : i + len(parts)] for i in range(0, len(verdicts), len(parts))]
            report[way] = summarise(turns[0], dict(zip(SHAPES, turns[1:])))
            report[way]["verdicts"] = turns

    print(f"{len(parts)} mẫu. Lỗi không ra OK, trên mẫu vốn ra OK: chỉ hình dạng | ảnh màu giữ nguyên | có tô sáng tối")
    lines = [(f"{s[0]:6s} {s[1]:.0f} mm Ø{s[2]:.0f} mm", [report[w]["shapes"][i]["caught"] for w in WAYS])
             for i, s in enumerate(SHAPES)]
    lines += [(label, [report[w][key] for w in WAYS]) for label, key in (("chỏm cầu", "smooth"), ("tất cả", "caught"))]
    for label, counts in lines:
        print(f"  {label:18s}", " | ".join(f"{n:3d}/{total:3d} {n / total:4.0%}" for n, total in counts))
    out = with_network / "characterization_colour.json"
    out.write_text(json.dumps(report, indent=2))
    print(f"Đã lưu {out}")


if __name__ == "__main__":
    main()
