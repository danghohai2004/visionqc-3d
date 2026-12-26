"""Kiểm thử trang xem nhanh: không con nào cần người xem được phép biến mất, và ảnh phải đúng chỗ nghi ngờ."""

import io
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from review_page import HALF, Part, build_page, cut, main, read_log, split, tiles  # noqa: E402

HEADER = "file,part,row,col,verdict,reason,score_mm,appearance,threshold_mm,defects,seconds,heatmap"
SPOT = "100:120:0.999:3.10:appearance"


def _row(file: str, verdict: str, spots: str = "", part: str = "") -> str:
    return f'"{file}",{part},,,{verdict},"",0.2,0.9,0.42,{spots},0.2,""'


@pytest.fixture
def log(tmp_path):
    def write(*rows: str, header: str = HEADER) -> Path:
        path = tmp_path / "log.csv"
        path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
        return path

    return write


def _data(page: str) -> dict:
    return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)[1])


def test_only_doubtful_parts_need_a_person(log) -> None:
    parts, hidden = read_log(log(
        _row("a/001.tiff", "OK"), _row("a/002.tiff", "REVIEW", f"{SPOT};7:8:0.4:1.00:shape"),
        _row("a/003.tiff", "NG", SPOT), _row("a/004.tiff", "UNMEASURABLE"), _row("a/005.tiff", "ERROR"),
        _row("a/006.tiff", "REVIEW", SPOT, part="3"),
    ))

    assert parts == [
        Part("a/002.tiff", "", ((100, 120), (7, 8))), Part("a/006.tiff", "3", ((100, 120),)),
    ]
    assert hidden == {"OK": 1, "NG": 1, "UNMEASURABLE": 1, "ERROR": 1}


def test_a_part_logged_twice_stops_the_script(log) -> None:
    """Chương trình ghi nối vào log cũ, nên hai lượt có thể trùng tên file mà khác sản phẩm."""
    with pytest.raises(ValueError, match="001.tiff"):
        read_log(log(_row("001.tiff", "REVIEW", SPOT), _row("001.tiff", "OK")))


def test_two_parts_of_one_frame_are_not_duplicates(log) -> None:
    parts, _ = read_log(log(_row("001.tiff", "REVIEW", SPOT, "1"), _row("001.tiff", "REVIEW", SPOT, "2")))
    assert [part.part for part in parts] == ["1", "2"]


@pytest.mark.parametrize("header, row", [
    (HEADER.replace("defects", "other"), _row("001.tiff", "REVIEW", SPOT)),
    (HEADER, _row("001.tiff", "REVIEW", "100:left:0.9:1.00:shape")),
    (HEADER, _row("001.tiff", "MAYBE", SPOT)),
])
def test_an_unknown_log_stops_the_script(log, header, row) -> None:
    with pytest.raises(ValueError):
        read_log(log(row, header=header))


def test_close_spots_share_a_picture_and_distant_ones_get_their_own() -> None:
    near, far = (100 + HALF // 2, 120), (100, 120 + HALF)
    parts = [Part("1", "", ((100, 120), near, far)), Part("2", "", ((5, 5),)), Part("3", "", ())]

    assert tiles(parts) == [(0, ((100, 120), near)), (0, (far,)), (1, ((5, 5),)), (2, ())]


def test_picture_is_centred_on_the_spot_even_at_the_border() -> None:
    rgb = np.zeros((300, 400, 3), np.uint8)
    rgb[2:7, 393:398] = 180  # vết sáng sát góc trên bên phải

    seen = np.asarray(Image.open(io.BytesIO(cut(rgb, ((4, 395),)))).convert("L"))

    assert seen.shape[0] == seen.shape[1]
    middle = seen.shape[0] // 2
    assert seen[middle - 3 : middle + 4, middle - 3 : middle + 4].min() > 150
    assert seen[: middle // 4].max() < 60  # phần ngoài ảnh gốc để đen


def test_every_spot_is_circled() -> None:
    grey = np.full((300, 400, 3), 60, np.uint8)
    plain = np.asarray(Image.open(io.BytesIO(cut(grey, ())))).astype(int)
    one, two = (np.asarray(Image.open(io.BytesIO(cut(grey, spots)))).astype(int)
                for spots in (((150, 200),), ((150, 200), (150, 200 + HALF // 2))))
    yellow = [int((im[..., 0] - im[..., 2] > 80).sum()) for im in (plain, one, two)]

    assert yellow[0] == 0 < yellow[1] < yellow[2]


def test_split_keeps_order_and_loses_nothing() -> None:
    assert split(list(range(45)), 20) == [list(range(20)), list(range(20, 40)), list(range(40, 45))]
    assert split([], 20) == []


def test_page_carries_every_part_and_survives_odd_names() -> None:
    parts = [Part("</script><b>.tiff", "", ()), Part("2.tiff", "4", ())]
    page = build_page(parts, [[(0, b"one"), (1, b"two")], [(1, b"three")]], {"NG": 5})

    data = _data(page)
    assert [part["file"] for part in data["parts"]] == ["</script><b>.tiff", "2.tiff"]
    assert [[tile["part"] for tile in screen] for screen in data["screens"]] == [[0, 1], [1]]
    assert data["hidden"] == {"NG": 5}
    assert "http" not in re.sub(r'"[A-Za-z0-9+/=]{200,}"', "", page)  # mở được khi không có mạng


def _run(monkeypatch, tmp_path, log_path, *extra) -> Path:
    out = tmp_path / "review.html"
    monkeypatch.setattr(sys, "argv", ["review_page.py", "--log", str(log_path), "--rgb-dir",
                                      str(tmp_path / "rgb"), "--out", str(out), *extra])
    main()
    return out


def test_script_writes_one_page_from_a_log(log, tmp_path, monkeypatch) -> None:
    (tmp_path / "rgb").mkdir()
    for name in ("001", "002", "003"):
        Image.new("RGB", (400, 300), (90, 90, 90)).save(tmp_path / f"rgb/{name}.png")
    path = log(*[_row(f"xyz/{name}.tiff", "REVIEW", SPOT) for name in ("001", "002", "003")])

    data = _data(_run(monkeypatch, tmp_path, path, "--per-screen", "2").read_text(encoding="utf-8"))

    assert [len(screen) for screen in data["screens"]] == [2, 1]
    assert [part["file"] for part in data["parts"]] == [f"xyz/{n}.tiff" for n in ("001", "002", "003")]


def test_missing_picture_stops_the_script_and_writes_nothing(log, tmp_path, monkeypatch) -> None:
    (tmp_path / "rgb").mkdir()
    with pytest.raises(SystemExit, match="001.png"):
        _run(monkeypatch, tmp_path, log(_row("001.tiff", "REVIEW", SPOT)))
    assert not (tmp_path / "review.html").exists()


def test_nothing_to_review_is_said_plainly(log, tmp_path, monkeypatch) -> None:
    with pytest.raises(SystemExit, match="REVIEW"):
        _run(monkeypatch, tmp_path, log(_row("001.tiff", "OK")))
