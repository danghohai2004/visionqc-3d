"""Gọi chương trình kiểm tra C++ từ Python.

Python chọn ngưỡng, tạo lỗi giả và tính chỉ số; việc đo do chương trình C++ làm,
nên số liệu công bố là số liệu của đúng chương trình được triển khai.
"""

from __future__ import annotations

import csv
import os
import subprocess
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import tifffile

from visionqc.baseline3d import Limits

BINARY = Path(__file__).resolve().parents[2] / "cpp/build/visionqc"
_FAILED = 4  # mã 0–3 là kết luận OK, cần người xem, NG, không đo được


def _call(arguments: Sequence[object]) -> None:
    if not BINARY.exists():
        raise FileNotFoundError(f"Chưa có {BINARY}; hãy build phần C++ (xem README)")
    # Mỗi tiến trình một luồng; song song hoá bằng cách chạy nhiều tiến trình.
    done = subprocess.run(
        [str(BINARY), *map(str, arguments)],
        env={**os.environ, "OMP_NUM_THREADS": "1"},
        capture_output=True,
        text=True,
    )
    if done.returncode not in range(_FAILED):
        errors = [line for line in done.stdout.splitlines() if line.startswith("ERROR")]
        raise RuntimeError(
            f"Chương trình C++ thoát với mã {done.returncode}:\n"
            + "\n".join([*errors, done.stderr.strip()])
        )


def build_model(
    out: Path,
    xyz_paths: Sequence[Path],
    nearest: int,
    threshold: float | None = None,
    limits: Limits = Limits(),
    review: float | None = None,
) -> None:
    """Tạo file mô hình từ các mẫu tốt."""
    options = ["--out", out, "--nearest", nearest]
    options += ["--cluster-radius", limits.cluster_radius_mm]
    options += ["--max-missing", limits.max_missing_share]
    options += ["--min-height", limits.min_height_mm]
    if threshold is not None:
        options += ["--threshold", repr(float(threshold))]
    if review is not None:
        options += ["--review-mm", repr(float(review))]
    _call(["build-model", *options, *xyz_paths])


def _parse(row: dict[str, str]) -> dict:
    defects = [item.split(":") for item in row["defects"].split(";") if item]
    return {
        "verdict": row["verdict"],
        "reason": row["reason"],
        "score": float(row["score_mm"]) if row["score_mm"] else None,
        "seconds": float(row["seconds"]),
        "defects": [
            {"row": int(r), "col": int(c), "peak_mm": float(p), "size_mm": float(s)}
            for r, c, p, s in defects
        ],
        "heat": tifffile.imread(row["heatmap"]) if row["heatmap"] else None,
    }


def _inspect_batch(
    paths: Sequence[Path], model: Path, threshold: float, heatmaps: bool
) -> list[dict]:
    with TemporaryDirectory(prefix="visionqc_") as folder:
        log = Path(folder) / "log.csv"
        options = ["--model", model, "--threshold", repr(float(threshold)), "--log", log]
        if heatmaps:
            options += ["--heatmap-dir", folder]
        _call(["inspect", *options, *paths])
        with log.open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        if [row["file"] for row in rows] != [str(path) for path in paths]:
            raise RuntimeError("Log của chương trình C++ không khớp với danh sách file")
        return [_parse(row) for row in rows]


def inspect_files(
    paths: Sequence[Path],
    model: Path,
    threshold: float,
    workers: int,
    heatmaps: bool = False,
) -> list[dict]:
    """Kiểm tra nhiều file, kết quả theo đúng thứ tự đầu vào.

    File nào không xử lý được thì ném RuntimeError, không bỏ qua.
    """
    batches = [
        [paths[i] for i in part]
        for part in np.array_split(np.arange(len(paths)), max(1, workers))
        if len(part)
    ]
    with ThreadPoolExecutor(max(1, workers)) as pool:
        results = pool.map(lambda b: _inspect_batch(b, model, threshold, heatmaps), batches)
        return [row for batch in results for row in batch]
