"""Huấn luyện mạng nhìn ảnh màu, chỉ từ mẫu tốt và lỗi giả.

Ví dụ:
    python scripts/train_network.py data --config configs/cable_gland.yaml   # đo mẫu và lỗi giả
    python scripts/train_network.py steps --config configs/cable_gland.yaml  # chọn số bước
    python scripts/train_network.py gate --config configs/cable_gland.yaml   # có dùng được không
"""

from __future__ import annotations

import os

# Mỗi tiến trình con dùng 1 luồng; phải đặt trước khi import numpy/open3d.
os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
from collections import Counter  # noqa: E402
from collections.abc import Callable  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from functools import partial  # noqa: E402
from multiprocessing import get_context  # noqa: E402
from pathlib import Path  # noqa: E402
from tempfile import TemporaryDirectory  # noqa: E402

import numpy as np  # noqa: E402
import tifffile  # noqa: E402
import yaml  # noqa: E402

from evaluate_3d import MODEL_NAME, choose_references, split_held_out  # noqa: E402
from inspect_dataset import (  # noqa: E402  (cũng thêm src/ vào sys.path)
    DEFAULT_CONFIG,
    DEFAULT_OUT_DIR,
    resolve_dataset_root,
)
from visionqc import cpp_engine  # noqa: E402
from visionqc.baseline3d import NEAREST_TEMPLATES, Limits, read_scene  # noqa: E402
from visionqc.evaluate import review_limits  # noqa: E402
from visionqc.inspection import input_problem, part_region, surface_score  # noqa: E402
from visionqc.mvtec3d import Sample, list_samples, load_rgb, load_xyz  # noqa: E402
from visionqc.synthetic import (  # noqa: E402
    SURFACE_KINDS,
    add_defect,
    height_map,
    paint_defect,
)

INDEX_NAME = "index.json"
NO_THRESHOLD = 1e9  # chỉ lấy điểm số và bản đồ, chưa kết luận

# Lỗi hình dạng đo thêm trên mỗi mẫu tốt. Kiểu ở nhóm "gate" không có ở hai nhóm kia.
GROUP_FAULTS = {
    "learn": ("dent", "dent", "hollow", "hollow", "lost", "lost"),
    "tune": ("dent", "hollow", "lost"),
    "gate": ("bulge",) * 8 + ("cut",) * 8,
}
FAULT_SIZES = {  # khoảng đường kính, khoảng độ sâu (mm)
    "dent": ((2.0, 8.0), (0.3, 1.5)),
    "hollow": ((2.0, 8.0), (0.3, 1.5)),
    "lost": ((2.0, 6.0), (0.0, 0.0)),
    "bulge": ((4.0, 4.0), (1.0, 1.0)),
    "cut": ((3.0, 3.0), (0.0, 0.0)),
}

# Vết trên ảnh màu đặt lên mỗi mẫu khi chấm điểm: kiểu, cỡ (mm), số vị trí.
TUNE_MARKS = tuple(
    (kind, size, 1) for kind in ("stain", "patch") for size in (2.0, 3.0, 5.0, 8.0)
)
GATE_MARKS = (("rough", 3.0, 8), ("rough", 7.0, 8), ("scratch", 5.0, 8), ("scratch", 10.0, 8))
REVIEW_SHARE = 0.10  # phần hàng tốt được phép không ra OK
STEP_CHOICES = (4000, 8000, 16000)
WORKERS = 6  # tiến trình chuẩn bị ảnh học; không ảnh hưởng tới kết quả
SEEDS = (0, 1, 2)  # quyết định theo hạt giống đầu tiên


@dataclass(frozen=True)
class ShapeFault:
    """Một lỗi hình dạng giả trên một mẫu tốt; ảnh màu không đổi."""

    kind: str
    heat: np.ndarray  # toàn 0 nếu máy từ chối đo
    mask: np.ndarray
    region: np.ndarray  # vùng vật sau khi có lỗi: cụt ở mép làm vật nhỏ đi
    score: float  # vô cùng nếu máy từ chối đo, vì sản phẩm đó không thể ra OK


@dataclass(frozen=True)
class Part:
    """Một mẫu tốt đo được, kèm các lỗi hình dạng giả đặt lên nó."""

    stem: str
    rgb: np.ndarray
    heat: np.ndarray
    score: float
    mask: np.ndarray
    region: np.ndarray
    ground_xy: np.ndarray
    shapes: list[ShapeFault]


def _save_part(out: Path, model: Path, limits: Limits, job: tuple) -> str:
    """Đo một mẫu và các lỗi giả của nó, ghi ra file; trả về lý do nếu không đo được."""
    group, order, sample = job
    xyz = load_xyz(sample.xyz_path)
    problem = input_problem(read_scene(xyz, limits), limits)
    if problem:
        return problem
    kinds, scenes, masks = GROUP_FAULTS[group], [xyz], []
    for j, kind in enumerate(kinds):
        rng = np.random.default_rng((order, j))
        diameter, depth = (rng.uniform(*span) for span in FAULT_SIZES[kind])
        scene, mask = add_defect(xyz, kind, diameter, depth, rng, limits)
        scenes.append(scene)
        masks.append(mask)
    with TemporaryDirectory(prefix="visionqc_") as folder:
        paths = [Path(folder) / f"{i:02}.tiff" for i in range(len(scenes))]
        for path, scene in zip(paths, scenes):
            tifffile.imwrite(path, scene, photometric="rgb")
        good, *faults = cpp_engine.inspect_files(paths, model, NO_THRESHOLD, 1, heatmaps=True)
    if good["score"] is None:
        return good["reason"]
    part, _, ground_xy = height_map(xyz, limits)
    empty = np.zeros_like(good["heat"])
    np.savez_compressed(
        out / group / f"{sample.stem}.npz",
        rgb=load_rgb(sample.rgb_path),
        heat=good["heat"],
        score=good["score"],
        mask=part,
        region=part_region(part),
        ground_xy=ground_xy.astype(np.float32),
        shape_kinds=kinds,
        shape_heats=[empty if fault["heat"] is None else fault["heat"] for fault in faults],
        shape_masks=masks,
        shape_regions=[part_region(height_map(scene, limits)[0]) for scene in scenes[1:]],
        shape_scores=[np.inf if fault["score"] is None else fault["score"] for fault in faults],
    )
    return ""


def make_data(root: Path, out: Path, templates: int, limits: Limits, workers: int) -> dict:
    """Tạo dữ liệu cho cả ba nhóm. ``index.json`` ghi sau cùng: có nó mới là đã đủ."""
    shutil.rmtree(out, ignore_errors=True)
    references, held_out = choose_references(
        list_samples(root, "train"), templates, limits, workers
    )
    learn, tune = split_held_out(held_out)
    groups: dict[str, list[Sample]] = {
        "learn": learn, "tune": tune, "gate": list_samples(root, "validation"),
    }
    for group in groups:
        (out / group).mkdir(parents=True)
    model = out / MODEL_NAME
    cpp_engine.build_model(
        model, [s.xyz_path for s in references], NEAREST_TEMPLATES, limits=limits
    )
    jobs = [(group, i, s) for group, samples in groups.items() for i, s in enumerate(samples)]
    with get_context("spawn").Pool(workers) as pool:
        problems = pool.map(partial(_save_part, out, model, limits), jobs, chunksize=1)
    index: dict = {
        "references": [s.stem for s in references],
        "groups": {group: [] for group in groups},
        "dropped": {},
    }
    for (group, _, sample), problem in zip(jobs, problems):
        if problem:
            index["dropped"][f"{group}/{sample.stem}"] = problem
        else:
            index["groups"][group].append(sample.stem)
    (out / INDEX_NAME).write_text(json.dumps(index, indent=2))
    return index


def _load_part(path: Path) -> Part:
    with np.load(path) as file:
        saved = dict(file)
    shapes = [
        ShapeFault(str(kind), heat, mask, region, float(score))
        for kind, heat, mask, region, score in zip(
            *(saved.pop(f"shape_{n}") for n in ("kinds", "heats", "masks", "regions", "scores"))
        )
    ]
    return Part(stem=path.stem, score=float(saved.pop("score")), shapes=shapes, **saved)


def load_group(folder: Path, group: str) -> list[Part]:
    """Đọc một nhóm: ``learn`` để huấn luyện, ``tune`` để chỉnh, ``gate`` để kiểm tra."""
    index = folder / INDEX_NAME
    if not index.exists():
        raise FileNotFoundError(f"Chưa có {index}: hãy chạy lệnh data, hoặc lần trước bị ngắt")
    stems = json.loads(index.read_text())["groups"][group]
    return [_load_part(folder / group / f"{stem}.npz") for stem in stems]


def score_group(
    see: Callable[[np.ndarray, np.ndarray], np.ndarray], parts: list[Part], marks: tuple
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Điểm hình dạng (hàng 0) và điểm bề mặt (hàng 1) của mẫu tốt và của từng loại lỗi giả.
    Bảng của lỗi giả có thêm hai hàng: điểm của chính mẫu đó khi chưa có lỗi.

    ``see(ảnh màu, bản đồ lệch)`` trả về xác suất lỗi của từng pixel.
    """
    good, faults = [], {}
    for i, part in enumerate(parts):
        good.append((part.score, surface_score(see(part.rgb, part.heat), part.region)))
        for m, (kind, size, count) in enumerate(marks):
            for j in range(count):
                rng = np.random.default_rng((i, m, j))
                rgb, _ = paint_defect(part.rgb, part.mask, part.ground_xy, kind, size, rng)
                scores = part.score, surface_score(see(rgb, part.heat), part.region)
                faults.setdefault(f"{kind} {size:g} mm", []).append((*scores, *good[-1]))
        for fault in part.shapes:
            refused = np.isinf(fault.score)
            seen = 0.0 if refused else surface_score(see(part.rgb, fault.heat), fault.region)
            faults.setdefault(fault.kind, []).append((fault.score, seen, *good[-1]))
    return np.array(good).T, {name: np.array(scores).T for name, scores in faults.items()}


def _not_ok(scores: np.ndarray, limits: list[float]) -> int:
    """Số sản phẩm có ít nhất một điểm vượt ngưỡng; thiếu ngưỡng thứ hai thì chỉ xét hình dạng."""
    return int((scores[: len(limits)] > np.array(limits)[:, None]).any(axis=0).sum())


def gate_result(tune: np.ndarray, good: np.ndarray, faults: dict[str, np.ndarray]) -> dict:
    """Ngưỡng lấy từ mẫu tốt của nhóm chỉnh, rồi đếm trên nhóm khác."""
    limits = review_limits(tune, REVIEW_SHARE)
    shape_only = review_limits(tune[:1], REVIEW_SHARE)
    # Mẫu vốn đã bị giữ lại thì đặt lỗi gì lên cũng "bắt được"; phải đếm riêng phần còn lại.
    fair = {n: s[:, (s[2:] <= np.array(limits)[:, None]).all(axis=0)] for n, s in faults.items()}
    return {
        "limits": limits,
        "shape_only_limit": shape_only[0],
        "parts": good.shape[1],
        "held": _not_ok(good, limits),
        "held_by_shape_only": _not_ok(good, shape_only),
        "caught": {name: [_not_ok(s, limits), s.shape[1]] for name, s in faults.items()},
        "caught_on_ok_parts": {name: [_not_ok(s, limits), s.shape[1]] for name, s in fair.items()},
        "caught_by_shape_only": {name: _not_ok(s, shape_only) for name, s in faults.items()},
    }


def best_step(curve: list[dict]) -> int:
    """Số bước bắt được nhiều nhất; bằng nhau thì lấy số ít hơn."""
    return max(curve, key=lambda point: point["caught"])["steps"]


def gate_passed(result: dict, max_held: int) -> dict[str, bool]:
    """Ba điều kiện của cổng, so bằng số đếm để không sai vì làm tròn."""
    alone = result["caught_by_shape_only"]
    marks = {n: c for n, c in result["caught"].items() if n.split()[0] in SURFACE_KINDS}
    shapes = {n: c for n, c in result["caught"].items() if n not in marks}
    return {
        "surface": all(10 * caught >= 9 * total for caught, total in marks.values()),
        "shape": all(50 * (alone[n] - caught) <= total for n, (caught, total) in shapes.items()),
        "good": result["held"] <= max_held,
    }


def refuse_third_run(path: Path) -> list[dict]:
    """Các lần chạy cổng trước đây; chạy mãi tới khi đạt thì cổng không còn ý nghĩa."""
    runs = json.loads(path.read_text()) if path.exists() else []
    if len(runs) >= 2:
        raise SystemExit(f"Cổng đã chạy đủ hai lần, xem {path}")
    return runs


def choose_steps(folder: Path) -> dict:
    """Huấn luyện riêng từng độ dài rồi chấm trên nhóm chỉnh. Không đọc nhóm kiểm tra."""
    from visionqc.appearance import LEARNED, probability, train

    learn, tune = (load_group(folder / "data", group) for group in ("learn", "tune"))
    curve = []
    for steps in STEP_CHOICES:
        net = train(learn, LEARNED, steps, SEEDS[0], workers=WORKERS)
        good, faults = score_group(partial(probability, net), tune, TUNE_MARKS)
        result = gate_result(good, good, faults)
        rates = {name: caught / total for name, (caught, total) in result["caught"].items()}
        caught = float(np.mean(list(rates.values())))
        curve.append({"steps": steps, "caught": caught, "detail": result})
        print(f"{steps} bước: {caught:.1%}", rates, result["limits"], flush=True)
    chosen = {"seed": SEEDS[0], "steps": best_step(curve), "curve": curve}
    (folder / "steps.json").write_text(json.dumps(chosen, indent=2))
    return chosen


def run_gate(folder: Path, max_held: int, reuse: int | None = None) -> dict:
    """Huấn luyện ba hạt giống rồi thử với các kiểu lỗi mạng chưa từng học.

    ``reuse`` là số thứ tự lần chạy trước để dùng lại mạng của nó, khi chỉ đổi cách tính
    điểm: huấn luyện lại sẽ là thêm một lần bốc thăm.
    """
    import torch

    from visionqc.appearance import LEARNED, SurfaceNet, probability, train

    path = folder / "gate.json"
    runs = refuse_third_run(path)
    steps = json.loads((folder / "steps.json").read_text())["steps"]
    learn, tune, gate = (load_group(folder / "data", group) for group in GROUP_FAULTS)
    source = reuse or len(runs) + 1
    run: dict = {"steps": steps, "max_held": max_held, "weights_from": source, "seeds": []}
    for seed in SEEDS:
        weights = folder / f"gate{source}_seed{seed}.pt"
        if reuse:
            net = SurfaceNet().to("cuda" if torch.cuda.is_available() else "cpu").eval()
            net.load_state_dict(torch.load(weights))
        else:
            net = train(learn, LEARNED, steps, seed, workers=WORKERS)
            torch.save(net.state_dict(), weights)
        see = partial(probability, net)
        limits_from, _ = score_group(see, tune, ())
        result = gate_result(limits_from, *score_group(see, gate, GATE_MARKS))
        run["seeds"].append({"seed": seed, **result, "passed": gate_passed(result, max_held)})
        print(json.dumps(run["seeds"][-1], ensure_ascii=False), flush=True)
    path.write_text(json.dumps([*runs, run], indent=2))
    return run


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=("data", "steps", "gate"))
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument(
        "--reuse-run", type=int, default=None, help="gate: dùng lại mạng của lần chạy này"
    )
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    folder = DEFAULT_OUT_DIR / root.name / "network"
    if args.command == "data":
        limits = Limits(**config["inspection"])
        index = make_data(
            root, folder / "data", config["baseline3d"]["templates"], limits, args.workers
        )
        print("Số mẫu:", {group: len(stems) for group, stems in index["groups"].items()})
        print("Bị bỏ:", len(index["dropped"]), dict(Counter(index["dropped"].values())))
    elif args.command == "steps":
        print("Chọn:", choose_steps(folder)["steps"], "bước")
    else:
        run = run_gate(folder, config["network"]["gate_max_held"], args.reuse_run)
        passed = run["seeds"][0]["passed"]
        print("ĐẠT" if all(passed.values()) else "KHÔNG ĐẠT", passed)


if __name__ == "__main__":
    main()
