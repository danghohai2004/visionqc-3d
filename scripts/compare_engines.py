"""Đối chiếu bản C++ với bản Python trên cùng dữ liệu; thoát mã 1 nếu không khớp.

Chạy evaluate_3d.py với cả hai --engine trước. Tiêu chí: cùng ngưỡng thì cùng kết
luận ở mọi mẫu có điểm cách ngưỡng hơn 0,05 mm, cùng lý do ở mọi mẫu không đo
được, và image AUROC lệch không quá 0,005.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from evaluate_3d import OUT_DIRS
from inspect_dataset import DEFAULT_OUT_DIR
from visionqc.evaluate import auroc

MARGIN_MM, AUROC_GAP = 0.05, 0.005


def read_scores(path: Path) -> dict[tuple, dict]:
    with path.open(newline="") as file:
        return {(r["split"], r["type"], r["stem"]): r for r in csv.DictReader(file)}


def _test_auroc(rows: dict[tuple, dict]) -> float:
    test = [(k[1], float(r["score_mm"])) for k, r in rows.items() if k[0] == "test" and r["score_mm"]]
    return auroc([s for kind, s in test if kind != "good"], [s for kind, s in test if kind == "good"])


def compare(python: dict[tuple, dict], cpp: dict[tuple, dict], threshold: float) -> dict:
    if python.keys() != cpp.keys():
        raise ValueError("Hai file điểm không cùng danh sách mẫu")
    gaps, problems = [], []
    for key, a in python.items():
        b = cpp[key]
        if not a["score_mm"] or not b["score_mm"]:
            if (a["verdict"], a["reason"]) != (b["verdict"], b["reason"]):
                problems.append(f"{'/'.join(key)}: {a['reason']!r} ≠ {b['reason']!r}")
            continue
        x, y = float(a["score_mm"]), float(b["score_mm"])
        gaps.append(abs(x - y))
        if (x > threshold) != (y > threshold) and abs(x - threshold) > MARGIN_MM:
            problems.append(f"{'/'.join(key)}: {x:.3f} mm và {y:.3f} mm")
    auroc_gap = abs(_test_auroc(python) - _test_auroc(cpp))
    if auroc_gap > AUROC_GAP:
        problems.append(f"image AUROC lệch {auroc_gap:.4f}")
    return {
        "samples": len(python),
        "score_gap_mm": {
            "median": float(np.median(gaps)),
            "p95": float(np.quantile(gaps, 0.95)),
            "max": float(np.max(gaps)),
        },
        "image_auroc_gap": auroc_gap,
        "problems": problems,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    folders = {name: DEFAULT_OUT_DIR / folder for name, folder in OUT_DIRS.items()}
    parser.add_argument("python", nargs="?", type=Path, default=folders["python"] / "scores.csv")
    parser.add_argument("cpp", nargs="?", type=Path, default=folders["cpp"] / "scores.csv")
    parser.add_argument("--threshold", type=float, default=None, help="mặc định: ngưỡng bản Python")
    args = parser.parse_args()
    threshold = args.threshold
    if threshold is None:
        threshold = json.loads((args.python.parent / "metrics.json").read_text())["threshold_mm"]
    report = compare(read_scores(args.python), read_scores(args.cpp), threshold)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(1 if report["problems"] else 0)


if __name__ == "__main__":
    main()
