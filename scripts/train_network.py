"""Huấn luyện mạng nhìn ảnh màu từ mẫu tốt, lỗi giả và một nửa số lỗi thật.

Ví dụ:
    python scripts/train_network.py data --config configs/cable_gland.yaml   # đo mọi ảnh cần dùng
    python scripts/train_network.py real-gate --config configs/cable_gland.yaml   # có dùng được không
    python scripts/train_network.py real-gate --rehearse ...   # chạy thử, không đọc ảnh test
    python scripts/train_network.py recheck --config configs/cable_gland.yaml   # chấm lại khi cách đo đổi, không học
    python scripts/train_network.py final --config configs/cable_gland.yaml   # mô hình giao đi, sau khi qua cổng
"""

from __future__ import annotations

import os

# Mỗi tiến trình con dùng 1 luồng; phải đặt trước khi import numpy/open3d.
os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
from collections import Counter  # noqa: E402
from collections.abc import Callable, Sequence  # noqa: E402
from dataclasses import dataclass, replace  # noqa: E402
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
from visionqc.camera import MILD, SEVERE  # noqa: E402
from visionqc.evaluate import (  # noqa: E402
    review_limits,
    threshold_from_good,
    upper_bound,
)
from visionqc.inspection import (  # noqa: E402
    Verdict,
    brightness,
    input_problem,
    network_tile,
    part_region,
    surface_score,
)
from visionqc.mvtec3d import (  # noqa: E402
    Sample,
    binary_mask,
    list_samples,
    load_gt,
    load_rgb,
    load_xyz,
)
from visionqc.synthetic import add_defect, height_map, paint_defect, shade  # noqa: E402

INDEX_NAME = "index.json"
NO_THRESHOLD = 1e9  # chỉ lấy điểm số và bản đồ, chưa kết luận

# Lỗi hình dạng giả đo thêm trên mỗi mẫu tốt. Nhóm "tune" chỉ cần chúng để diễn tập cổng.
GROUP_FAULTS = {
    "learn": ("dent", "dent", "hollow", "hollow", "lost", "lost"),
    "tune": ("dent", "hollow", "lost"),
}
FAULT_SIZES = {  # khoảng đường kính, khoảng độ sâu (mm)
    "dent": ((2.0, 8.0), (0.3, 1.5)),
    "hollow": ((2.0, 8.0), (0.3, 1.5)),
    "lost": ((2.0, 6.0), (0.0, 0.0)),
}

# Cổng cho mạng đã học lỗi thật: chốt trước khi đo, chỉ chạy một lần.
BASE, STEPS, SEEDS = 12, 16000, (0, 1, 2)  # cỡ mạng và số bước đã chọn ở các thử nghiệm trước
WORKERS = 6  # tiến trình chuẩn bị ảnh học; không ảnh hưởng tới kết quả
REVIEW_SHARE = 0.10  # phần hàng tốt được phép không ra OK
MAX_MISSED, MAX_GOOD_HELD = 4, 5
# Ảnh màu xấu đi: mọi kiểu nhẹ phải đạt, kiểu nặng chỉ để công bố. Ngưỡng vẫn lấy từ ảnh sạch.
MAX_MILD_MISSED, MAX_MILD_HELD = 8, 18  # trên 87 lỗi thật và trên 91 mẫu tốt nhóm chỉnh
# Chấm lại các mạng đã qua cổng sau khi đổi cách đo: chỉ để biết kết quả có kém đi không.
MAX_RECHECK_MISSED, MAX_RECHECK_MILD_MISSED = 2, 3
CONDITIONS = {
    f"{group}/{name}": change
    for group, changes in (("mild", MILD), ("severe", SEVERE))
    for name, change in changes.items()
}
MAX_GAP = 1e-3  # chênh lệch cho phép giữa điểm bề mặt của PyTorch và của chương trình C++
SHAPE_KINDS = ("bent", "cut")  # phép đo hình dạng vốn đã bắt tốt, mạng không được làm kém đi


@dataclass(frozen=True)
class ShapeFault:
    """Một lỗi hình dạng giả trên một mẫu tốt."""

    kind: str
    rgb: np.ndarray  # chỗ lõm được tô lại sáng tối; "lost" giữ nguyên ảnh màu
    heat: np.ndarray  # toàn 0 nếu máy từ chối đo
    mask: np.ndarray
    region: np.ndarray  # vùng vật sau khi có lỗi: cụt ở mép làm vật nhỏ đi
    score: float  # vô cùng nếu máy từ chối đo, vì sản phẩm đó không thể ra OK


@dataclass(frozen=True)
class Part:
    """Một mẫu tốt đo được, kèm các lỗi hình dạng giả đặt lên nó (nếu có)."""

    stem: str
    rgb: np.ndarray
    heat: np.ndarray
    score: float
    mask: np.ndarray
    region: np.ndarray
    ground_xy: np.ndarray
    shapes: list[ShapeFault]


@dataclass(frozen=True)
class RealDefect:
    """Một ảnh lỗi thật của ``test``, đo được."""

    kind: str
    stem: str
    rgb: np.ndarray
    heat: np.ndarray
    score: float
    mask: np.ndarray  # vật
    region: np.ndarray
    defect: np.ndarray  # vùng lỗi do người làm bộ ảnh đánh dấu


def _name(group: str, sample: Sample) -> str:
    """Tên trong nhóm. Các split đều đánh số từ 000, nên phải ghi rõ nguồn."""
    if group == "real":
        return f"{sample.defect_type}/{sample.stem}"
    return sample.stem if sample.split == "train" else f"{sample.split}_{sample.stem}"


def _defect_area(sample: Sample, shape: tuple[int, int]) -> np.ndarray:
    area = binary_mask(load_gt(sample.gt_path))
    if area.shape != shape or not area.any():
        name = f"{sample.defect_type}/{sample.stem}"
        raise ValueError(f"Vùng lỗi của {name} trống hoặc khác cỡ ảnh: {area.shape}, {shape}")
    return area


def _save_part(out: Path, model: Path, limits: Limits, job: tuple) -> str:
    """Đo một mẫu và các lỗi giả của nó, ghi ra file; trả về lý do nếu không đo được."""
    group, order, sample = job
    xyz = load_xyz(sample.xyz_path)
    extra = {"defect": _defect_area(sample, xyz.shape[:2])} if group == "real" else {}
    problem = input_problem(read_scene(xyz, limits), limits)
    if problem:
        return problem
    rgb = load_rgb(sample.rgb_path)
    kinds, scenes, masks, pictures = GROUP_FAULTS.get(group, ()), [xyz], [], []
    for j, kind in enumerate(kinds):
        rng = np.random.default_rng((order, j))
        diameter, depth = (rng.uniform(*span) for span in FAULT_SIZES[kind])
        scene, mask = add_defect(xyz, kind, diameter, depth, rng, limits)
        scenes.append(scene)
        masks.append(mask)
        pictures.append(rgb if kind == "lost" else shade(rgb, xyz, scene, limits))
    with TemporaryDirectory(prefix="visionqc_") as folder:
        paths = [Path(folder) / f"{i:02}.tiff" for i in range(len(scenes))]
        for path, scene in zip(paths, scenes):
            tifffile.imwrite(path, scene, photometric="rgb")
        good, *faults = cpp_engine.inspect_files(paths, model, NO_THRESHOLD, 1, heatmaps=True)
    if good["score"] is None:
        return good["reason"]
    part, _, ground_xy = height_map(xyz, limits)
    empty = np.zeros_like(good["heat"])
    path = out / group / f"{_name(group, sample)}.npz"
    path.parent.mkdir(exist_ok=True)
    np.savez_compressed(
        path,
        rgb=rgb,
        heat=good["heat"],
        score=good["score"],
        mask=part,
        region=part_region(part),
        ground_xy=ground_xy.astype(np.float32),
        shape_kinds=kinds,
        shape_rgbs=pictures,
        shape_heats=[empty if fault["heat"] is None else fault["heat"] for fault in faults],
        shape_masks=masks,
        shape_regions=[part_region(height_map(scene, limits)[0]) for scene in scenes[1:]],
        shape_scores=[np.inf if fault["score"] is None else fault["score"] for fault in faults],
        **extra,
    )
    return ""


def make_data(root: Path, out: Path, templates: int, limits: Limits, workers: int) -> dict:
    """Tạo dữ liệu cho cả bốn nhóm. ``index.json`` ghi sau cùng: có nó mới là đã đủ.

    ``learn`` để huấn luyện, ``tune`` để lấy ngưỡng, ``real`` là lỗi thật của ``test``,
    ``good`` là mẫu tốt của ``test``, chỉ để chấm.
    """
    shutil.rmtree(out, ignore_errors=True)
    references, held_out = choose_references(
        list_samples(root, "train"), templates, limits, workers
    )
    learn, tune = split_held_out(held_out)
    test = list_samples(root, "test")
    groups: dict[str, list[Sample]] = {
        "learn": learn,
        "tune": tune + list_samples(root, "validation"),
        "real": [sample for sample in test if not sample.is_good],
        "good": [sample for sample in test if sample.is_good],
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
            index["dropped"][f"{group}/{_name(group, sample)}"] = problem
        else:
            index["groups"][group].append(_name(group, sample))
    (out / INDEX_NAME).write_text(json.dumps(index, indent=2))
    return index


def _load_part(path: Path) -> Part:
    with np.load(path) as file:
        saved = dict(file)
    shapes = [
        ShapeFault(str(kind), rgb, heat, mask, region, float(score))
        for kind, rgb, heat, mask, region, score in zip(
            *(saved.pop(f"shape_{n}") for n in ("kinds", "rgbs", "heats", "masks", "regions", "scores"))
        )
    ]
    return Part(stem=path.stem, score=float(saved.pop("score")), shapes=shapes, **saved)


def load_group(folder: Path, group: str) -> list[Part]:
    """Đọc các mẫu tốt của nhóm ``learn``, ``tune`` hoặc ``good``."""
    names = read_index(folder)["groups"][group]
    return [_load_part(folder / group / f"{name}.npz") for name in names]


def read_index(folder: Path) -> dict:
    index = folder / INDEX_NAME
    if not index.exists():
        raise FileNotFoundError(f"Chưa có {index}: hãy chạy lệnh data, hoặc lần trước bị ngắt")
    return json.loads(index.read_text())


def load_defects(folder: Path) -> list[RealDefect]:
    """Các lỗi thật đo được. Lỗi máy từ chối đo chỉ có tên trong ``dropped`` của index.json."""
    defects = []
    for name in read_index(folder)["groups"]["real"]:
        with np.load(folder / "real" / f"{name}.npz") as file:
            fields = {key: file[key] for key in ("rgb", "heat", "mask", "region", "defect")}
            score = float(file["score"])
        kind, stem = name.split("/")
        defects.append(RealDefect(kind=kind, stem=stem, score=score, **fields))
    return defects


def split_halves(names: list[str], same_part: list[list[str]]) -> tuple[list[str], list[str]]:
    """Chia lỗi thật thành hai nửa theo từng loại, mỗi nửa là một khối số thứ tự liền nhau.

    ``same_part`` là các nhóm ảnh chụp cùng một con: cả nhóm về nửa đang giữ nhiều ảnh của
    nhóm hơn, bằng nhau thì về nửa đầu.
    """
    grouped = [name for group in same_part for name in group]
    if len(set(grouped)) != len(grouped) or not set(grouped) <= set(names):
        raise ValueError(f"same_part có tên lạ hoặc tên lặp lại: {same_part}")
    first = set()
    for kind in {name.split("/")[0] for name in names}:
        block = sorted(name for name in names if name.split("/")[0] == kind)
        first |= set(block[: (len(block) + 1) // 2])
    for group in same_part:
        if 2 * len(first & set(group)) >= len(group):
            first |= set(group)
        else:
            first -= set(group)
    ordered = sorted(names)
    return [n for n in ordered if n in first], [n for n in ordered if n not in first]


@dataclass(frozen=True)
class GateData:
    learn: list[Part]
    tune: list[Part]  # chỉ để lấy ngưỡng
    good: list[Part]  # chỉ để chấm
    defects: list[RealDefect]
    refused: list[str]  # lỗi thật máy từ chối đo: không ra OK, và không có gì để học
    good_refused: int


def load_gate_data(folder: Path) -> GateData:
    dropped = [name.split("/", 1) for name in read_index(folder)["dropped"]]
    return GateData(
        *(load_group(folder, group) for group in ("learn", "tune", "good")),
        defects=load_defects(folder),
        refused=[name for group, name in dropped if group == "real"],
        good_refused=sum(group == "good" for group, _ in dropped),
    )


def rehearsal_data(folder: Path) -> GateData:
    """Dữ liệu để chạy thử trọn cổng: "lỗi thật" là mẫu nhóm chỉnh mang lỗi giả."""
    learn, tune = (load_group(folder, group) for group in ("learn", "tune"))
    defects = []
    for i, part in enumerate(tune[::2]):
        faults = [fault for fault in part.shapes if np.isfinite(fault.score)]
        rgb, heat, score, region = part.rgb, part.heat, part.score, part.region
        if faults and i % 2:
            fault = faults[i % len(faults)]
            rgb, heat, score = fault.rgb, fault.heat, fault.score
            region, area = fault.region, fault.mask
        else:
            rng = np.random.default_rng(i)
            rgb, area = paint_defect(rgb, part.mask, part.ground_xy, "scratch", 8.0, rng)
        kind = ("bent", "cut", "hole", "thread")[i % 4]
        defects.append(RealDefect(kind, f"{i // 4:03}", rgb, heat, score, part.mask, region, area))
    rest = tune[1::2]
    return GateData(learn, rest[1:], rest[:1], defects, ["bent/999"], 0)


def _names(defects: Sequence[RealDefect]) -> list[str]:
    return [f"{defect.kind}/{defect.stem}" for defect in defects]


def _trained(
    folder: Path, label: str, data: GateData, names: list[str], steps: int, may_train: bool = True
) -> list:
    """Ba mạng học từ các lỗi thật trong ``names``; mạng đã học đúng như vậy thì đọc lại."""
    import torch

    from visionqc import appearance

    real = [defect for name, defect in zip(_names(data.defects), data.defects) if name in names]
    recipe = {"steps": steps, "base": BASE, "real": _names(real), "images": "degraded, dents with light"}
    nets = []
    for seed in SEEDS:
        path = folder / f"real_{label}_seed{seed}.pt"
        saved = torch.load(path) if path.exists() else {}
        if saved.get("recipe") == recipe:
            net = appearance.SurfaceNet(BASE).to("cuda" if torch.cuda.is_available() else "cpu")
            net.load_state_dict(saved["weights"])
            net.eval()
        elif not may_train:
            raise SystemExit(f"Chưa có trọng số đúng công thức ở {path}")
        else:
            net = appearance.train(
                data.learn, appearance.LEARNED, steps, seed, BASE, workers=WORKERS, real=real
            )
            torch.save({"recipe": recipe, "weights": net.state_dict()}, path)
        nets.append(net)
        print(f"{label}, hạt giống {seed}: xong", flush=True)
    return nets


def _not_ok(scores: np.ndarray, limits: list[float]) -> np.ndarray:
    """Sản phẩm nào có ít nhất một điểm vượt ngưỡng; thiếu ngưỡng thứ hai thì chỉ xét hình dạng."""
    return (scores[: len(limits)] > np.array(limits)[:, None]).any(axis=0)


def _scores(nets: list, items: Sequence[Part | RealDefect]) -> np.ndarray:
    """Điểm hình dạng (hàng 0) và điểm bề mặt (hàng 1)."""
    from visionqc import appearance

    surface = []
    for item in items:
        tile = network_tile(item.mask, appearance.CROP)
        seen = appearance.probability(nets, item.rgb[tile], item.heat[tile])
        surface.append(surface_score(seen, item.region[tile]))
    return np.array([[item.score for item in items], surface])


def _judge(nets: list, data: GateData, names: list[str]) -> dict:
    """Chấm các lỗi thật trong ``names`` và mọi mẫu tốt, bằng các mạng chưa học ``names``."""
    tune, good = _scores(nets, data.tune), _scores(nets, data.good)
    defects = [d for name, d in zip(_names(data.defects), data.defects) if name in names]
    seen = _scores(nets, defects)
    limits = review_limits(tune, REVIEW_SHARE)
    shape_only = review_limits(tune[:1], REVIEW_SHARE)

    def held(items: Sequence[Part | RealDefect], change: Callable) -> int:
        changed = [replace(item, rgb=change(item.rgb)) for item in items]
        return int(_not_ok(_scores(nets, changed), limits).sum())

    return {
        "limits": limits,
        "conditions": {
            name: {
                "tune_held": held(data.tune, change),
                "good_held": held(data.good, change) + data.good_refused,
                "missed": len(defects) - held(defects, change),
            }
            for name, change in CONDITIONS.items()
        },
        "shape_only_limit": shape_only[0],
        "tune_held": int(_not_ok(tune, limits).sum()),
        "good_held": int(_not_ok(good, limits).sum()) + data.good_refused,
        "good_held_by_shape_only": int(_not_ok(good, shape_only).sum()) + data.good_refused,
        "good_scores": good.T.tolist(),
        "defects": {
            name: {
                "shape_mm": float(shape),
                "surface": float(surface),
                "ok": bool(shape <= limits[0] and surface <= limits[1]),
                "ok_by_shape_only": bool(shape <= shape_only[0]),
            }
            for name, (shape, surface) in zip(_names(defects), seen.T)
        },
    }


def real_gate_passed(result: dict) -> dict[str, bool]:
    """Bốn điều kiện của cổng."""
    missed, alone = result["missed"], result["missed_by_shape_only"]
    mild = [seen for name, seen in result["conditions"].items() if name.startswith("mild/")]
    return {
        "missed": sum(count for count, _ in missed.values()) <= MAX_MISSED,
        "good": result["good_held"] <= MAX_GOOD_HELD,
        "bent_and_cut": all(missed[kind][0] <= alone[kind] for kind in SHAPE_KINDS),
        "mild_images": all(
            seen["missed"] <= MAX_MILD_MISSED and seen["tune_held"] <= MAX_MILD_HELD for seen in mild
        ),
    }


def _halves(
    folder: Path, data: GateData, same_part: list[list[str]], steps: int, may_train: bool
) -> dict[str, tuple[list[str], list]]:
    """Mỗi nửa lỗi thật, kèm ba mạng chỉ học nửa kia."""
    halves = split_halves(sorted([*_names(data.defects), *data.refused]), same_part)
    return {
        half: (own, _trained(folder, f"for_{half}", data, other, steps, may_train))
        for half, own, other in zip("AB", halves, halves[::-1])
    }


def _summary(halves: dict[str, dict], data: GateData) -> dict:
    """Gộp kết quả của hai nửa."""
    names = sorted([*_names(data.defects), *data.refused])
    judged = {n: d for half in halves.values() for n, d in half["defects"].items()}

    def per_kind(chosen: Sequence[str]) -> dict[str, int]:
        found = Counter(name.split("/")[0] for name in chosen)
        return {kind: found[kind] for kind in sorted({name.split("/")[0] for name in names})}

    missed = [name for name, defect in judged.items() if defect["ok"]]
    totals = per_kind(names)
    both = halves.values()
    return {
        "halves": halves,
        "defects": len(names),
        "refused": data.refused,
        "missed": {kind: [n, totals[kind]] for kind, n in per_kind(missed).items()},
        "missed_total": len(missed),
        "missed_rate_upper_95": upper_bound(len(missed), len(names)),
        "missed_by_shape_only": per_kind([n for n, d in judged.items() if d["ok_by_shape_only"]]),
        # Lỗi bản chỉ đo hình dạng cho qua mà mạng giữ lại, và ngược lại.
        "gained": sorted(n for n, d in judged.items() if d["ok_by_shape_only"] and not d["ok"]),
        "lost": sorted(n for n, d in judged.items() if d["ok"] and not d["ok_by_shape_only"]),
        # Mẫu tốt bị giữ: lấy nửa tệ hơn. Lỗi sót: cộng cả hai nửa, mỗi lỗi được chấm một lần.
        "conditions": {
            name: {
                "tune_held": max(half["conditions"][name]["tune_held"] for half in both),
                "good_held": max(half["conditions"][name]["good_held"] for half in both),
                "missed": sum(half["conditions"][name]["missed"] for half in both),
            }
            for name in CONDITIONS
        },
        "good_parts": len(data.good) + data.good_refused,
        "good_held": float(np.mean([half["good_held"] for half in both])),
        "good_held_by_shape_only": float(
            np.mean([half["good_held_by_shape_only"] for half in both])
        ),
    }


def run_real_gate(
    folder: Path, data: GateData, same_part: list[list[str]], steps: int = STEPS
) -> dict:
    """Mỗi nửa lỗi thật được chấm bởi các mạng chỉ học nửa kia. Chỉ chấm được một lần."""
    path = folder / "real_gate.json"
    if path.exists():
        raise SystemExit(f"Cổng chỉ được chấm một lần, xem {path}")
    halves = _halves(folder, data, same_part, steps, may_train=True)
    result: dict = {"status": "started", "steps": steps, "seeds": SEEDS, "same_part": same_part}
    path.write_text(json.dumps(result))  # từ đây là đã nhìn kết quả, không được làm lại
    result |= _summary({half: _judge(nets, data, own) for half, (own, nets) in halves.items()}, data)
    result["passed"] = real_gate_passed(result)
    result |= {"status": "done", "seeds": list(SEEDS)}
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return result


def _need_passed_gate(folder: Path) -> None:
    gate = folder / "real_gate.json"
    result = json.loads(gate.read_text()) if gate.exists() else {}
    if result.get("status") != "done" or not all(result["passed"].values()):
        raise SystemExit(f"Mạng chưa qua cổng nên không được dùng, xem {gate}")


def recheck_passed(result: dict) -> dict[str, bool]:
    """Kết quả chấm lại có kém đi không."""
    mild = [seen for name, seen in result["conditions"].items() if name.startswith("mild/")]
    return {
        "missed": sum(n for n, _ in result["missed"].values()) <= MAX_RECHECK_MISSED,
        "good": all(half["good_held"] <= MAX_GOOD_HELD for half in result["halves"].values()),
        "mild_images": all(
            seen["missed"] <= MAX_RECHECK_MILD_MISSED and seen["tune_held"] <= MAX_MILD_HELD
            for seen in mild
        ),
    }


def recheck(folder: Path, data: GateData, same_part: list[list[str]], steps: int = STEPS) -> dict:
    """Chấm lại các mạng đã qua cổng, sau khi cách đo hoặc phần ảnh mạng nhìn đã đổi.

    Mỗi mạng vẫn chỉ chấm nửa nó chưa học. Các ảnh này đã được nhìn ở cổng, nên kết quả chỉ
    cho biết bản mới có kém đi không, không phải bằng chứng mới.
    """
    _need_passed_gate(folder)
    halves = _halves(folder, data, same_part, steps, may_train=False)
    result = _summary({half: _judge(nets, data, own) for half, (own, nets) in halves.items()}, data)
    result["passed"] = recheck_passed(result)
    (folder / "recheck.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return result


def make_final(
    root: Path, folder: Path, out: Path, reject_keep: float, limits: Limits, workers: int
) -> dict:
    """Tạo mô hình giao đi vào ``out``: ba mạng học mọi lỗi thật đo được, ngưỡng lấy từ mẫu tốt.

    Không còn ảnh lỗi nào mà các mạng này chưa thấy, nên không có số bắt lỗi của riêng chúng;
    số công bố là số của cổng. Ở đây chỉ kiểm tra chương trình C++ kết luận giống hệt Python.
    """
    _need_passed_gate(folder)
    data = load_gate_data(folder / "data")
    nets = _trained(folder, "final", data, _names(data.defects), STEPS)
    return _package(root, folder, out, data, nets, reject_keep, limits, workers)


def make_halves(
    root: Path,
    folder: Path,
    same_part: list[list[str]],
    reject_keep: float,
    limits: Limits,
    workers: int,
) -> dict[str, dict]:
    """Hai mô hình ``half_A`` và ``half_B`` để minh hoạ: mỗi mô hình chưa từng thấy lỗi của nửa nó chấm."""
    _need_passed_gate(folder)
    data = load_gate_data(folder / "data")
    return {
        half: _package(root, folder, folder / f"half_{half}", data, nets, reject_keep, limits, workers)
        for half, (_, nets) in _halves(folder, data, same_part, STEPS, may_train=False).items()
    }


def _package(
    root: Path,
    folder: Path,
    out: Path,
    data: GateData,
    nets: list,
    reject_keep: float,
    limits: Limits,
    workers: int,
) -> dict:
    """Đóng gói mạng, mẫu tham chiếu và ngưỡng; báo lỗi nếu C++ và Python kết luận khác nhau."""
    from visionqc import appearance

    scores = _scores(nets, data.tune)
    # Ngưỡng NG như evaluate_3d.py: mọi mẫu train đo được mà không làm mẫu tham chiếu.
    train = [part.score for part in data.learn + data.tune if "_" not in part.stem]
    threshold = threshold_from_good(train, reject_keep)
    shape, surface = review_limits(scores, REVIEW_SHARE)
    # Mỗi ngưỡng bằng đúng điểm của một mẫu tốt. Nới bằng sai số làm tròn để mẫu đó vẫn OK.
    review = [min(shape + 1e-6, threshold), surface + 1e-4]
    held = _not_ok(scores, review)
    light = [brightness(part.rgb, part.mask) for part in data.tune]
    size = data.tune[0].rgb.shape[:2]
    network = cpp_engine.NetworkModel(
        out / "network.onnx",
        review[1],
        0.8 * min(light),
        1.2 * max(light),
        min(appearance.CROP, *size),
    )
    samples = {
        _name("tune", sample): sample
        for split in ("train", "validation")
        for sample in list_samples(root, split)
    }

    out.mkdir(parents=True, exist_ok=True)
    appearance.export_onnx(nets, network.onnx, size)
    model = out / MODEL_NAME
    cpp_engine.build_model(
        model,
        [samples[name].xyz_path for name in read_index(folder / "data")["references"]],
        NEAREST_TEMPLATES,
        threshold,
        limits,
        review[0],
        network,
    )
    tune = [samples[part.stem] for part in data.tune]
    judged = cpp_engine.inspect_files(
        [s.xyz_path for s in tune], model, threshold, workers, rgb_paths=[s.rgb_path for s in tune]
    )
    result = {
        "threshold_mm": threshold,
        "review_mm": review[0],
        "review_network": review[1],
        "brightness": [network.brightness_min, network.brightness_max],
        "tune_parts": len(tune),
        "held": int(held.sum()),
        "held_by_program": sum(part["verdict"] != Verdict.OK for part in judged),
        "largest_gap": max(abs(part["appearance"] - s) for part, s in zip(judged, scores[1])),
    }
    if result["largest_gap"] > MAX_GAP or [p["verdict"] != Verdict.OK for p in judged] != held.tolist():
        model.unlink()
        raise RuntimeError(f"Chương trình C++ chấm lệch so với Python: {result}")
    (out / "network.json").write_text(json.dumps(result, indent=2))
    return result


def _report(result: dict) -> None:
    summary = {k: v for k, v in result.items() if k != "halves"}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("ĐẠT" if all(result["passed"].values()) else "KHÔNG ĐẠT")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=("data", "real-gate", "recheck", "final"))
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument(
        "--rehearse", action="store_true", help="real-gate: chạy thử bằng lỗi giả, 200 bước"
    )
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    folder = DEFAULT_OUT_DIR / root.name / "network"
    if args.command == "data":
        index = make_data(
            root,
            folder / "data",
            config["baseline3d"]["templates"],
            Limits(**config["inspection"]),
            args.workers,
        )
        print("Số mẫu:", {group: len(names) for group, names in index["groups"].items()})
        print("Bị bỏ:", index["dropped"])
        return
    if args.command == "final":
        result = make_final(
            root,
            folder,
            DEFAULT_OUT_DIR / root.name / "with_network",
            config["threshold"]["reject_keep"],
            Limits(**config["inspection"]),
            args.workers,
        )
        print(json.dumps(result, indent=2))
        return
    if args.command == "recheck":
        same_part = config["network"]["same_part"]
        result = recheck(folder, load_gate_data(folder / "data"), same_part)
        _report(result)
        if all(result["passed"].values()):
            reject_keep, limits = config["threshold"]["reject_keep"], Limits(**config["inspection"])
            make_halves(root, folder, same_part, reject_keep, limits, args.workers)
        return
    if args.rehearse:
        with TemporaryDirectory(prefix="visionqc_") as name:
            result = run_real_gate(Path(name), rehearsal_data(folder / "data"), [], steps=200)
    else:
        data = load_gate_data(folder / "data")
        result = run_real_gate(folder, data, config["network"]["same_part"])
    _report(result)


if __name__ == "__main__":
    main()
