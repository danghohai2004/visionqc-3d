"""Đo xem ảnh màu giúp bắt vết lõm và cục lồi nhỏ được bao nhiêu, so với chỉ đo hình dạng.

Mặc định: mỗi lỗi giả trên mẫu validation được kiểm tra ba lần: chỉ đo hình dạng; mô hình có mạng
với ảnh màu giữ nguyên, như khi camera không thấy gì; và mô hình đó với ảnh màu được tô lại sáng tối.

--frames: giống sản xuất hơn. 91 mẫu tốt mạng chưa học, sáu con một khung, ảnh hơi kém, lỗi trơn và
nông hơn, vị trí bốc lại mỗi lần. Kèm một lượt vết 0,05 mm, để biết máy có bắt nhầm cách tô không.

Cần chạy evaluate_3d.py và train_network.py final trước.

Ví dụ:
    python scripts/characterize_colour.py --config configs/cable_gland.yaml --frames
"""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from functools import partial
from itertools import product
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import tifffile
import yaml
from PIL import Image

from evaluate_3d import MODEL_NAME, output_dir
from inspect_dataset import DEFAULT_CONFIG, resolve_dataset_root
from measure_speed import CELL, CELLS
from train_network import _name, read_index
from visionqc import cpp_engine
from visionqc.baseline3d import Limits, read_scene
from visionqc.camera import MILD
from visionqc.frames import compose_frame, paint_frame, pixel_pitch
from visionqc.inspection import input_problem
from visionqc.mvtec3d import Sample, list_samples, load_rgb, load_xyz
from visionqc.synthetic import LIGHTS, add_defect, shade

SMOOTH = ("hollow", "bulge")  # chỏm cầu, giống vết lõm thật hơn thành đứng của dent và bump
# Loại, độ sâu mm, đường kính mm.
SHAPES = tuple(product(("dent", "bump", *SMOOTH), (1.0,), (2.0, 3.0, 4.0, 6.0)))
FRAME_SHAPES = tuple(product(SMOOTH, (0.3, 0.5, 1.0), (2.0, 4.0, 6.0)))
FAINT_MM = 0.05  # vết không đáng kể: máy không nên giữ lại vì nó
FAINT_SHAPES = tuple(product(SMOOTH, (FAINT_MM,), (4.0, 6.0)))


def _with_defect(
    xyz_path: Path, rgb_path: Path, seed, shape: tuple | None, limits: Limits, lights=LIGHTS
) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """Ảnh 3D có lỗi, ảnh màu gốc và ảnh màu dưới từng kiểu sáng; ``shape`` trống thì là mẫu gốc."""
    xyz, rgb = load_xyz(xyz_path), load_rgb(rgb_path)
    if shape is None:
        return xyz, rgb, dict.fromkeys(lights, rgb)
    kind, depth, diameter = shape
    after, _ = add_defect(xyz, kind, diameter, depth, np.random.default_rng(seed), limits)
    return after, rgb, {light: shade(rgb, xyz, after, limits, light) for light in lights}


def _save(folder: Path, index: int, xyz: np.ndarray, pictures: dict[str, np.ndarray]) -> None:
    for name in ("xyz", *pictures):
        (folder / name).mkdir(parents=True, exist_ok=True)
    tifffile.imwrite(folder / "xyz" / f"{index:04}.tiff", xyz, photometric="rgb")
    for name, picture in pictures.items():
        Image.fromarray(picture).save(folder / name / f"{index:04}.png")


def make_images(folder: Path, limits: Limits, job: tuple) -> None:
    """Một con một ảnh, kèm hai ảnh màu: giữ nguyên và tô sáng tối."""
    index, *item = job
    xyz, rgb, lit = _with_defect(*item, limits, ("fitted",))
    _save(folder, index, xyz, {"unchanged": rgb, **lit})


def make_frame(folder: Path, limits: Limits, pitch: float, job: tuple) -> list[np.ndarray]:
    """Một khung nhiều con, ảnh màu kém đi theo kiểu ``change``; trả về tâm từng con.

    Mỗi kiểu sáng một ảnh màu, cùng một ảnh 3D.
    """
    index, items, change = job
    parts = [_with_defect(xyz, rgb, seed, shape, limits) for xyz, rgb, _, seed, shape in items]
    turns = [item[2] for item in items]
    shapes = [part[0] for part in parts]
    frame, centres = compose_frame(shapes, CELLS, CELL, turns, None, limits, pitch)
    pictures = {
        light: MILD[change](
            paint_frame(shapes, [part[2][light] for part in parts], CELLS, CELL, turns, limits, pitch)
        )
        for light in LIGHTS
    }
    _save(folder, index, frame, pictures)
    return centres


def plan_rounds(parts: int) -> list[list[tuple]]:
    """Lỗi của từng con trong từng lượt. Lượt đầu là vết không đáng kể; sau đó mỗi loại lỗi rơi
    vào một nửa số con, không con nào gặp hai lần cùng một loại."""
    faint = [FAINT_SHAPES[part % len(FAINT_SHAPES)] for part in range(parts)]
    count = len(FRAME_SHAPES)
    rounds = [
        [FRAME_SHAPES[(part + 2 * turn) % count] for part in range(parts)] for turn in range(count // 2)
    ]
    return [faint, *rounds]


def in_order(found: list[dict], centres: list) -> list[str]:
    """Kết luận của từng con theo thứ tự đặt vào khung."""
    nearest = [
        int(np.argmin([np.hypot(row["row"] - r, row["col"] - c) for r, c in centres])) for row in found
    ]
    if sorted(nearest) != list(range(len(centres))):
        raise ValueError(f"Chương trình thấy {len(found)} con trong khung {len(centres)} con: {nearest}")
    return [found[nearest.index(i)]["verdict"] for i in range(len(centres))]


def summarise(clean: list[str], rounds: list[list[tuple[tuple, str]]]) -> dict:
    """Số lỗi không ra OK và số lỗi, chỉ tính trên con ra OK khi chưa có lỗi.

    Mỗi lượt là lỗi và kết luận của từng con, cùng thứ tự với ``clean``.
    """
    caught, tried = Counter(), Counter()
    for found in rounds:
        for before, (shape, verdict) in zip(clean, found, strict=True):
            if before == "OK":
                tried[shape] += 1
                caught[shape] += verdict != "OK"

    def total(shapes: list[tuple]) -> list[int]:
        return [sum(caught[shape] for shape in shapes), sum(tried[shape] for shape in shapes)]

    return {
        "held_without_defect": [sum(verdict != "OK" for verdict in clean), len(clean)],
        "caught": total(list(tried)),
        "smooth": total([shape for shape in tried if shape[0] in SMOOTH]),
        "shapes": [
            {"kind": shape[0], "depth_mm": shape[1], "diameter_mm": shape[2], "caught": total([shape])}
            for shape in sorted(tried)
        ],
    }


def _print(report: dict, ways: list[str]) -> None:
    def line(label: str, counts: list[list[int]]) -> None:
        print(f"  {label:22s}", " | ".join(f"{n:3d}/{of:3d} {n / of:4.0%}" for n, of in counts))

    print("Không ra OK, trên con vốn ra OK:", " | ".join(ways))
    for i, shape in enumerate(report[ways[0]]["shapes"]):
        label = f"{shape['kind']:6s} {shape['depth_mm']:.2f} mm Ø{shape['diameter_mm']:.0f}"
        line(label, [report[way]["shapes"][i]["caught"] for way in ways])
    line("riêng chỏm cầu", [report[way]["smooth"] for way in ways])
    line("tất cả", [report[way]["caught"] for way in ways])
    line("giữ khi chưa có lỗi", [report[way]["held_without_defect"] for way in ways])


def measure_single(parts: list[Sample], models: dict, limits: Limits, workers: int) -> dict:
    # Hạt giống như characterize_3d.py, để so được với các số ở đó.
    jobs = [
        (len(parts) * turn + seed, sample.xyz_path, sample.rgb_path, seed, shape)
        for turn, shape in enumerate((None, *SHAPES))
        for seed, sample in enumerate(parts)
    ]
    report: dict = {}
    with TemporaryDirectory(prefix="visionqc_") as name:
        folder = Path(name)
        with get_context("spawn").Pool(workers) as pool:
            pool.map(partial(make_images, folder, limits), jobs)
        paths = sorted((folder / "xyz").iterdir())
        for way, kind in (("shape", "shape"), ("unchanged", "colour"), ("fitted", "colour")):
            pictures = [folder / way / f"{path.stem}.png" for path in paths] if kind == "colour" else None
            found = cpp_engine.inspect_files(paths, *models[kind], workers, rgb_paths=pictures)
            verdicts = [row["verdict"] for row in found]
            clean, *rest = (verdicts[i : i + len(parts)] for i in range(0, len(verdicts), len(parts)))
            rounds = [[(shape, verdict) for verdict in turn] for shape, turn in zip(SHAPES, rest)]
            report[way] = {**summarise(clean, rounds), "verdicts": [clean, *rest]}
    return report


def frame_jobs(parts: list[Sample]) -> tuple[list[Sample], list[list], list[tuple]]:
    """Thứ tự các con, lỗi của từng con trong từng lượt, và việc cho make_frame."""
    parts = [parts[i] for i in np.random.default_rng(0).permutation(len(parts))]
    size, changes = CELLS[0] * CELLS[1], list(MILD)
    rounds = [[None] * len(parts), *plan_rounds(len(parts))]
    jobs = []
    for turn, shapes in enumerate(rounds):
        # Chỗ nằm, hướng xoay và kiểu ảnh kém của mỗi khung giống nhau ở mọi lượt; chỉ lỗi thay đổi.
        for number, start in enumerate(range(0, len(parts), size)):
            items = [
                (parts[p].xyz_path, parts[p].rgb_path, (number + p) % 4, (turn, p), shapes[p])
                for p in range(start, min(start + size, len(parts)))
            ]
            jobs.append((len(jobs), items, changes[number % len(changes)]))
    return parts, rounds, jobs


def measure_frames(parts: list[Sample], models: dict, limits: Limits, workers: int) -> dict:
    parts, rounds, jobs = frame_jobs(parts)
    pitch = pixel_pitch(load_xyz(parts[0].xyz_path), limits)  # một camera cho mọi khung
    report: dict = {"parts": [sample.xyz_path.stem for sample in parts], "shapes": rounds}
    with TemporaryDirectory(prefix="visionqc_") as name:
        folder = Path(name)
        with get_context("spawn").Pool(workers) as pool:
            centres = pool.map(partial(make_frame, folder, limits, pitch), jobs, chunksize=1)
        paths = sorted((folder / "xyz").iterdir())
        for way, kind in (("shape", "shape"), *((light, "colour") for light in LIGHTS)):
            pictures = [folder / way / f"{path.stem}.png" for path in paths] if kind == "colour" else None
            found = cpp_engine.inspect_frames(paths, *models[kind], workers, pictures)
            verdicts = [v for rows, places in zip(found, centres) for v in in_order(rows, places)]
            clean, *rest = (verdicts[i : i + len(parts)] for i in range(0, len(verdicts), len(parts)))
            pairs = [list(zip(shapes, turn)) for shapes, turn in zip(rounds[1:], rest)]
            report[way] = {
                **summarise(clean, pairs[1:]),
                "faint": summarise(clean, pairs[:1])["caught"],
                "verdicts": [clean, *rest],
            }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--frames", action="store_true", help="phép thử giống sản xuất hơn")
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    limits = Limits(**yaml.safe_load(args.config.read_text(encoding="utf-8"))["inspection"])
    shape_only = output_dir(root, "cpp")
    with_network = shape_only.parent / "with_network"
    models = {
        kind: (folder / MODEL_NAME, json.loads((folder / numbers).read_text())["threshold_mm"])
        for kind, folder, numbers in (
            ("shape", shape_only, "metrics.json"), ("colour", with_network, "network.json"),
        )
    }
    if args.frames:
        names = read_index(shape_only.parent / "network/data")["groups"]["tune"]
        samples = {
            _name("tune", sample): sample
            for split in ("train", "validation")
            for sample in list_samples(root, split)
        }
        report = measure_frames([samples[name] for name in names], models, limits, args.workers)
        ways = ["shape", *LIGHTS]
        _print(report, ways)
        print("  vết 0,05 mm:", " | ".join(str(report[way]["faint"]) for way in ways))
    else:
        parts = [
            sample
            for sample in list_samples(root, "validation")
            if not input_problem(read_scene(load_xyz(sample.xyz_path), limits), limits)
        ]
        report = measure_single(parts, models, limits, args.workers)
        _print(report, ["shape", "unchanged", "fitted"])
    out = with_network / f"characterization_colour{'_frames' if args.frames else ''}.json"
    out.write_text(json.dumps(report, indent=2))
    print(f"Đã lưu {out}")


if __name__ == "__main__":
    main()
