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
        "row": int(row["row"]) if row["row"] else None,
        "col": int(row["col"]) if row["col"] else None,
        "verdict": row["verdict"],
        "reason": row["reason"],
        "score": float(row["score_mm"]) if row["score_mm"] else None,
        "seconds": float(row["seconds"]),  # cả file, kể cả khi ảnh có nhiều sản phẩm
        "defects": [
            {"row": int(r), "col": int(c), "peak_mm": float(p), "size_mm": float(s)}
            for r, c, p, s in defects
        ],
        "heat": tifffile.imread(row["heatmap"]) if row["heatmap"] else None,
    }


def _inspect_batch(
    paths: Sequence[Path], model: Path, threshold: float, multi: bool, heatmaps: bool
) -> list[list[dict]]:
    """Kết quả của từng file; mỗi file là danh sách các sản phẩm trong ảnh."""
    with TemporaryDirectory(prefix="visionqc_") as folder:
        log = Path(folder) / "log.csv"
        options = ["--model", model, "--threshold", repr(float(threshold)), "--log", log]
        if multi:
            options += ["--multi"]
        if heatmaps:
            options += ["--heatmap-dir", folder]
        _call(["inspect", *options, *paths])
        files: list[tuple[str, list[dict]]] = []
        with log.open(newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                if row["part"] in ("", "1"):  # dòng đầu tiên của một file
                    files.append((row["file"], []))
                files[-1][1].append(_parse(row))
        if [name for name, _ in files] != [str(path) for path in paths]:
            raise RuntimeError("Log của chương trình C++ không khớp với danh sách file")
        return [parts for _, parts in files]


def _inspect(
    paths: Sequence[Path],
    model: Path,
    threshold: float,
    workers: int,
    multi: bool,
    heatmaps: bool,
) -> list[list[dict]]:
    batches = [
        [paths[i] for i in part]
        for part in np.array_split(np.arange(len(paths)), max(1, workers))
        if len(part)
    ]
    with ThreadPoolExecutor(max(1, workers)) as pool:
        results = pool.map(
            lambda batch: _inspect_batch(batch, model, threshold, multi, heatmaps), batches
        )
        return [parts for batch in results for parts in batch]


def inspect_files(
    paths: Sequence[Path],
    model: Path,
    threshold: float,
    workers: int,
    heatmaps: bool = False,
) -> list[dict]:
    """Kiểm tra nhiều file, mỗi file một sản phẩm; kết quả theo đúng thứ tự đầu vào.

    File nào không xử lý được thì ném RuntimeError, không bỏ qua.
    """
    return [part for [part] in _inspect(paths, model, threshold, workers, False, heatmaps)]


def inspect_frames(
    paths: Sequence[Path], model: Path, threshold: float, workers: int
) -> list[list[dict]]:
    """Như inspect_files, nhưng mỗi file có nhiều sản phẩm, xếp từ trái sang phải.

    Khung trống cho một mục ``no_part``; ``row``, ``col`` là tâm sản phẩm theo pixel.
    """
    return _inspect(paths, model, threshold, workers, True, False)
