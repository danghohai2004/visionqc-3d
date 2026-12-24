"""Kiểm thử script kiểm tra dữ liệu (chạy trên dataset dowel nếu có)."""

import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "inspect_dataset.py"
DATASET_ROOT = PROJECT_ROOT / "datasets" / "mvtec_3d_ad" / "dowel"


def test_inspect_dataset_script_on_real_data(tmp_path: Path) -> None:
    if not DATASET_ROOT.exists():
        pytest.skip("Dataset dowel chưa được tải")

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--root",
            str(DATASET_ROOT),
            "--limit",
            "3",
            "--out-dir",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "train" in result.stdout
    assert "bent" in result.stdout
    assert "invalid" in result.stdout.lower()
    png_files = list(tmp_path.glob("*.png"))
    ply_files = list(tmp_path.glob("*.ply"))
    assert len(png_files) == 1
    assert len(ply_files) == 1
