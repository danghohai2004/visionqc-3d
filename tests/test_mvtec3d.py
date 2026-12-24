"""Kiểm thử đọc dữ liệu MVTec 3D-AD (RGB, XYZ, GT)."""

from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

from visionqc.mvtec3d import (
    binary_mask,
    dataset_summary,
    list_samples,
    load_gt,
    load_label_names,
    load_rgb,
    load_xyz,
    points_from_xyz,
    valid_mask,
)


def _write_rgb(path: Path, value: int = 128, shape=(16, 16, 3)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.full(shape, value, dtype=np.uint8)).save(path)


def _write_xyz(path: Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tifffile.imwrite(path, arr.astype(np.float32), photometric="rgb")


def _write_gt(path: Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr.astype(np.uint8), mode="L").save(path)


def _xyz_good(shape=(16, 16, 3)) -> np.ndarray:
    arr = np.zeros(shape, dtype=np.float32)
    arr[...] = [0.1, 0.2, 0.5]
    return arr


@pytest.fixture
def mini_dataset(tmp_path: Path) -> Path:
    root = tmp_path / "dowel"

    # train/good: 2 mẫu
    for i in range(2):
        stem = f"{i:03d}"
        _write_rgb(root / "train" / "good" / "rgb" / f"{stem}.png", 10 + i)
        _write_xyz(root / "train" / "good" / "xyz" / f"{stem}.tiff", _xyz_good())

    # validation/good: 1 mẫu
    _write_rgb(root / "validation" / "good" / "rgb" / "000.png", 20)
    _write_xyz(root / "validation" / "good" / "xyz" / "000.tiff", _xyz_good())

    # test/good: 1 mẫu, gt toàn 0
    _write_rgb(root / "test" / "good" / "rgb" / "000.png", 30)
    _write_xyz(root / "test" / "good" / "xyz" / "000.tiff", _xyz_good())
    _write_gt(root / "test" / "good" / "gt" / "000.png", np.zeros((16, 16)))

    # test/bent: 2 mẫu, mẫu 001 có pixel xyz = 0 (invalid)
    for i in range(2):
        stem = f"{i:03d}"
        _write_rgb(root / "test" / "bent" / "rgb" / f"{stem}.png", 40 + i)
        xyz = _xyz_good()
        if i == 1:
            xyz[0, 0] = 0.0
        _write_xyz(root / "test" / "bent" / "xyz" / f"{stem}.tiff", xyz)
        gt = np.zeros((16, 16), dtype=np.uint8)
        gt[4:8, 4:8] = 255
        _write_gt(root / "test" / "bent" / "gt" / f"{stem}.png", gt)

    # test/combined: 1 mẫu, mask nhiều nhãn
    _write_rgb(root / "test" / "combined" / "rgb" / "000.png", 50)
    _write_xyz(root / "test" / "combined" / "xyz" / "000.tiff", _xyz_good())
    gt = np.zeros((16, 16), dtype=np.uint8)
    gt[1:3, 1:3] = 253
    gt[5:7, 5:7] = 254
    gt[9:11, 9:11] = 255
    _write_gt(root / "test" / "combined" / "gt" / "000.png", gt)

    return root


def test_list_train_samples_pairs_rgb_and_xyz(mini_dataset: Path) -> None:
    samples = list_samples(mini_dataset, "train")

    assert len(samples) == 2
    assert [s.stem for s in samples] == ["000", "001"]
    first = samples[0]
    assert first.split == "train"
    assert first.defect_type == "good"
    assert first.is_good
    assert first.rgb_path.name == "000.png"
    assert first.xyz_path.name == "000.tiff"
    assert first.gt_path is None


def test_list_test_samples_covers_defects_and_gt(mini_dataset: Path) -> None:
    samples = list_samples(mini_dataset, "test")

    assert [(s.defect_type, s.stem) for s in samples] == [
        ("bent", "000"),
        ("bent", "001"),
        ("combined", "000"),
        ("good", "000"),
    ]
    assert all(s.gt_path is not None and s.gt_path.exists() for s in samples)
    assert [s.is_good for s in samples] == [False, False, False, True]


def test_list_samples_filter_by_defect_type(mini_dataset: Path) -> None:
    samples = list_samples(mini_dataset, "test", defect_type="bent")

    assert len(samples) == 2
    assert all(s.defect_type == "bent" for s in samples)


def test_missing_xyz_raises_file_not_found(mini_dataset: Path) -> None:
    (mini_dataset / "train" / "good" / "xyz" / "000.tiff").unlink()

    with pytest.raises(FileNotFoundError):
        list_samples(mini_dataset, "train")


def test_missing_gt_for_defect_raises_file_not_found(mini_dataset: Path) -> None:
    (mini_dataset / "test" / "bent" / "gt" / "000.png").unlink()

    with pytest.raises(FileNotFoundError):
        list_samples(mini_dataset, "test", defect_type="bent")


def test_dataset_summary_counts(mini_dataset: Path) -> None:
    assert dataset_summary(mini_dataset) == {
        "train": {"good": 2},
        "validation": {"good": 1},
        "test": {"bent": 2, "combined": 1, "good": 1},
    }


def test_load_rgb_xyz_gt(mini_dataset: Path) -> None:
    rgb = load_rgb(mini_dataset / "train" / "good" / "rgb" / "000.png")
    assert rgb.shape == (16, 16, 3)
    assert rgb.dtype == np.uint8
    assert (rgb == 10).all()

    xyz = load_xyz(mini_dataset / "test" / "bent" / "xyz" / "001.tiff")
    assert xyz.shape == (16, 16, 3)
    assert xyz.dtype == np.float32
    assert (xyz[0, 0] == 0).all()

    gt = load_gt(mini_dataset / "test" / "bent" / "gt" / "000.png")
    assert gt.shape == (16, 16)
    assert gt.dtype == np.uint8
    assert gt[4:8, 4:8].tolist() == [[255] * 4] * 4


def test_valid_mask_and_points_from_xyz() -> None:
    xyz = np.array(
        [
            [[1.0, 2.0, 3.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]],
            [[4.0, 5.0, 6.0], [7.0, 8.0, 9.0], [np.nan, 0.0, 0.0]],
        ],
        dtype=np.float32,
    )

    mask = valid_mask(xyz)
    assert mask.tolist() == [[True, False, False], [True, True, False]]

    pts = points_from_xyz(xyz)
    assert pts.shape == (3, 3)
    assert pts.dtype == np.float32
    np.testing.assert_allclose(
        pts, [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0, 8.0, 9.0]]
    )


def test_binary_mask() -> None:
    gt = np.array([[0, 253, 254, 255]], dtype=np.uint8)

    assert binary_mask(gt).tolist() == [[False, True, True, True]]


def test_label_names_come_from_class_ids(tmp_path: Path) -> None:
    (tmp_path / "class_ids.json").write_text('{"255": "thread", "0": "good"}')

    assert load_label_names(tmp_path) == {0: "good", 255: "thread"}


@pytest.mark.parametrize("extra", ["xyz/007.tiff", "gt/007.png"])
def test_file_without_rgb_is_an_error(mini_dataset: Path, extra: str) -> None:
    (mini_dataset / "test" / "bent" / extra).touch()

    with pytest.raises(FileNotFoundError, match="007"):
        list_samples(mini_dataset, "test")


def test_empty_folder_is_an_error(mini_dataset: Path) -> None:
    for path in (mini_dataset / "validation" / "good").rglob("*.*"):
        path.unlink()

    with pytest.raises(FileNotFoundError, match="validation"):
        list_samples(mini_dataset, "validation")


def test_load_xyz_rejects_wrong_shape(tmp_path: Path) -> None:
    path = tmp_path / "bad.tiff"
    tifffile.imwrite(path, np.zeros((16, 16), dtype=np.float32))

    with pytest.raises(ValueError):
        load_xyz(path)


def test_real_dowel_dataset_if_present() -> None:
    root = Path(__file__).resolve().parents[1] / "datasets" / "mvtec_3d_ad" / "dowel"
    if not root.exists():
        pytest.skip("Dataset dowel chưa được tải")

    summary = dataset_summary(root)
    assert summary["train"] == {"good": 288}
    assert summary["validation"] == {"good": 34}
    assert summary["test"] == {
        "bent": 27,
        "combined": 26,
        "contamination": 26,
        "cut": 25,
        "good": 26,
    }

    sample = list_samples(root, "test", defect_type="bent")[0]
    rgb = load_rgb(sample.rgb_path)
    xyz = load_xyz(sample.xyz_path)
    gt = load_gt(sample.gt_path)

    assert rgb.shape == (400, 400, 3)
    assert xyz.shape == (400, 400, 3)
    assert xyz.dtype == np.float32
    assert gt.shape == (400, 400)
    assert valid_mask(xyz).mean() > 0.9
    assert set(np.unique(gt).tolist()) <= {0, 255}
