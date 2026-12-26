"""Tạo trang xem nhanh cho người kiểm tra: nhiều chỗ nghi ngờ phóng to trên một màn hình.

Đọc log CSV của chương trình C++, lấy các sản phẩm REVIEW và ghi ra một file HTML mở bằng trình duyệt,
không cần mạng. Người xem bấm vào con hỏng; con không bấm được tính là tốt. Màn cuối lưu câu trả lời
ra CSV. Mọi ảnh nằm trong file HTML, nên mỗi lần chỉ hợp với khoảng 1.000 sản phẩm.

Mỗi lượt kiểm tra phải có log riêng, vì chương trình C++ ghi nối vào log cũ.

Ví dụ:
    python scripts/review_page.py --log results/log.csv --rgb-dir <thư mục ảnh màu> --out results/review.html
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from visionqc.inspection import Verdict  # noqa: E402
from visionqc.mvtec3d import load_rgb  # noqa: E402

HALF = 48  # pixel ảnh gốc từ tâm tới mép ô; đủ rộng để thấy chỗ nghi ngờ nằm ở đâu trên sản phẩm
SIDE = 240  # pixel, cạnh ô ảnh trong trang
RING = 0.45  # bán kính vòng khoanh, so với HALF
GAIN = 1.35  # ảnh gốc khá tối
PER_SCREEN = 20
ERROR = "ERROR"  # chương trình C++ ghi chữ này khi không đọc được file

Spot = tuple[int, int]  # hàng, cột trong ảnh gốc


@dataclass(frozen=True)
class Part:
    """Một sản phẩm cần người xem, chỗ nghi nhất đứng trước."""

    file: str
    part: str  # số thứ tự trong khung nhiều sản phẩm, trống nếu ảnh chỉ có một
    spots: tuple[Spot, ...]


def read_log(path: Path) -> tuple[list[Part], Counter]:
    """Các sản phẩm ``REVIEW`` theo thứ tự trong log, và số sản phẩm của các kết luận khác."""
    parts: list[Part] = []
    hidden: Counter = Counter()
    seen = set()
    with path.open(newline="", encoding="utf-8") as file:
        rows = csv.DictReader(file)
        missing = {"file", "part", "verdict", "defects"} - set(rows.fieldnames or ())
        if missing:
            raise ValueError(f"{path} không phải log của visionqc, thiếu cột {sorted(missing)}")
        for row in rows:
            name = (row["file"], row["part"])
            if name in seen:
                raise ValueError(f"{path} có hai dòng cho {row['file']}; mỗi lượt cần một log riêng")
            seen.add(name)
            if row["verdict"] == Verdict.REVIEW:
                spots = [item.split(":")[:2] for item in row["defects"].split(";") if item]
                parts.append(Part(*name, tuple((int(r), int(c)) for r, c in spots)))
            elif row["verdict"] == ERROR or row["verdict"] in list(Verdict):
                hidden[row["verdict"]] += 1
            else:
                raise ValueError(f"{path} có kết luận lạ: {row['verdict']}")
    return parts, hidden


def tiles(parts: Sequence[Part]) -> list[tuple[int, tuple[Spot, ...]]]:
    """Mỗi ô ảnh: số thứ tự sản phẩm và các chỗ nghi ngờ trong ô, chỗ đầu tiên nằm ở giữa."""
    result = []
    for index, part in enumerate(parts):
        groups: list[list[Spot]] = []
        for spot in part.spots:
            for group in groups:
                if max(abs(a - b) for a, b in zip(spot, group[0])) <= HALF // 2:
                    group.append(spot)
                    break
            else:
                groups.append([spot])
        result += [(index, tuple(group)) for group in groups or [[]]]
    return result


def cut(rgb: np.ndarray, spots: Sequence[Spot], side: int = SIDE) -> bytes:
    """Ảnh JPEG vuông quanh chỗ đầu tiên, mỗi chỗ một vòng khoanh. Không có chỗ nào thì lấy cả ảnh."""
    height, width = rgb.shape[:2]
    row, col = spots[0] if spots else (height // 2, width // 2)
    half = HALF if spots else max(height, width) // 2
    image = Image.fromarray(np.clip(rgb * GAIN, 0, 255).astype(np.uint8))
    image = image.crop((col - half, row - half, col + half, row + half))  # ngoài ảnh gốc là màu đen
    image = image.resize((side, side), Image.LANCZOS)
    paint, scale = ImageDraw.Draw(image), side / (2 * half)
    for r, c in spots:
        x, y, radius = (c - col + half) * scale, (r - row + half) * scale, RING * half * scale
        paint.ellipse((x - radius, y - radius, x + radius, y + radius), outline=(255, 214, 10), width=2)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def split(items: Sequence, size: int) -> list[list]:
    return [list(items[i : i + size]) for i in range(0, len(items), size)]


def build_page(
    parts: Sequence[Part], screens: Sequence[Sequence[tuple[int, bytes]]], hidden: Mapping[str, int]
) -> str:
    """Trang HTML đứng riêng. ``screens``: mỗi màn hình là các ô (số thứ tự sản phẩm, ảnh JPEG)."""
    data = {
        "parts": [{"file": part.file, "part": part.part} for part in parts],
        "screens": [
            [{"part": index, "image": base64.b64encode(image).decode()} for index, image in screen]
            for screen in screens
        ],
        "hidden": dict(hidden),
    }
    # Tên file có thể chứa "</script>", nên không để dấu < nào lọt vào phần dữ liệu.
    return PAGE.replace("{{DATA}}", json.dumps(data).replace("<", "\\u003c"))


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VisionQC review</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; background: #121216; color: #f2f2f2; font: 16px/1.4 system-ui, sans-serif; }
  header, footer { display: flex; justify-content: space-between; align-items: center; gap: 12px;
                   max-width: 1180px; margin: 0 auto; padding: 10px 12px; }
  h1 { font-size: 18px; margin: 0; }
  #tiles { display: grid; gap: 6px; justify-content: center; padding: 0 12px;
           grid-template-columns: repeat(5, min(19vw, calc((100vh - 150px) / 4))); }
  #tiles.single { grid-template-columns: min(92vw, calc(100vh - 150px), 480px); }
  .tile { position: relative; padding: 0; border: 0; background: #000; cursor: pointer; aspect-ratio: 1; }
  .tile img { width: 100%; height: 100%; display: block; }
  .tile:focus-visible, .action:focus-visible { outline: 3px solid #7ab8ff; outline-offset: 2px; }
  .tile[aria-pressed=true] { outline: 5px solid #ff3b30; outline-offset: -5px; }
  .tile[aria-pressed=true]::after { content: "DEFECT"; position: absolute; left: 0; right: 0; bottom: 0;
                                    background: #c4201a; color: #fff; font-weight: 700; padding: 2px; }
  .action { min-height: 48px; min-width: 96px; padding: 0 20px; border: 0; border-radius: 8px;
            background: #2f6fed; color: #fff; font: 600 17px system-ui, sans-serif; cursor: pointer; }
  .action:disabled { background: #3a3a42; color: #a0a0a8; cursor: default; }
  #back { background: #44444d; }
  #end { max-width: 700px; margin: 40px auto; padding: 0 16px; text-align: center; }
  @media (max-width: 700px) { #tiles { grid-template-columns: 1fr 1fr; } }
</style>
</head>
<body>
<div id="work">
  <header><h1>Tap every defective part</h1><span id="where"></span></header>
  <main id="tiles"></main>
  <footer><button class="action" id="back">Back</button><span id="count" aria-live="polite"></span>
          <button class="action" id="next">Next</button></footer>
</div>
<div id="end" hidden>
  <h1>Done</h1><p id="summary"></p><p id="hidden"></p>
  <button class="action" id="save">Save answers</button> <button class="action" id="again">Go back</button>
</div>
<script id="data" type="application/json">{{DATA}}</script>
<script>
"use strict";
const DATA = JSON.parse(document.getElementById("data").textContent);
const $ = (id) => document.getElementById(id);
const marked = new Set();                       // "màn:ô" của các ô bị bấm
const seconds = DATA.screens.map(() => 0);      // cộng dồn nếu quay lại xem
let screen = 0, since = 0;

function show(index) {
  screen = index;
  $("work").hidden = false;
  $("end").hidden = true;
  const grid = $("tiles");
  grid.className = DATA.screens[index].length === 1 ? "single" : "";
  grid.replaceChildren(...DATA.screens[index].map((tile, i) => {
    const button = document.createElement("button"), image = document.createElement("img");
    button.className = "tile";
    button.setAttribute("aria-label", `Part ${i + 1}`);
    button.setAttribute("aria-pressed", marked.has(`${index}:${i}`));
    image.src = "data:image/jpeg;base64," + tile.image;
    image.alt = "";
    button.append(image);
    button.onclick = () => {
      const key = `${index}:${i}`, on = !marked.has(key);
      if (on) marked.add(key); else marked.delete(key);
      button.setAttribute("aria-pressed", on);
      count();
    };
    return button;
  }));
  $("where").textContent = `screen ${index + 1} / ${DATA.screens.length}`;
  $("back").disabled = index === 0;
  $("next").disabled = true;                    // bấm hai lần liền tay không được nhảy qua một màn chưa xem
  setTimeout(() => { $("next").disabled = false; }, 600);
  window.scrollTo(0, 0);
  count();
  since = performance.now();
}

function count() {
  const n = DATA.screens[screen].filter((_, i) => marked.has(`${screen}:${i}`)).length;
  $("count").textContent = `${n} marked`;
}

function answers() {                            // một sản phẩm có nhiều ô: hỏng nếu bất kỳ ô nào bị bấm
  const rows = DATA.parts.map((part) => ({ ...part, answer: "good", seconds: 0 }));
  DATA.screens.forEach((tiles, s) => tiles.forEach((tile, i) => {
    if (marked.has(`${s}:${i}`)) rows[tile.part].answer = "defect";
    rows[tile.part].seconds += seconds[s] / tiles.length;
  }));
  return rows;
}

function finish() {
  $("work").hidden = true;
  $("end").hidden = false;
  const rows = answers(), bad = rows.filter((row) => row.answer === "defect").length;
  const total = seconds.reduce((a, b) => a + b, 0);
  $("summary").textContent = `${rows.length} parts: ${bad} defective, ${rows.length - bad} good. `
    + `${(total / rows.length).toFixed(1)} s per part.`;
  const others = Object.entries(DATA.hidden).map(([verdict, n]) => `${n} ${verdict}`).join(", ");
  $("hidden").textContent = others ? `Not shown here: ${others}.` : "";
}

function leave(next) {
  seconds[screen] += (performance.now() - since) / 1000;
  next();
}

$("next").onclick = () => leave(() => screen + 1 < DATA.screens.length ? show(screen + 1) : finish());
$("back").onclick = () => leave(() => show(screen - 1));
$("again").onclick = () => show(DATA.screens.length - 1);
$("save").onclick = () => {
  const quote = (text) => `"${String(text).replaceAll('"', '""')}"`;
  const lines = answers().map((r) => [quote(r.file), r.part, r.answer, r.seconds.toFixed(2)].join(","));
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([["file,part,answer,seconds", ...lines, ""].join("\\n")],
                                           { type: "text/csv" }));
  link.download = "answers.csv";
  link.click();
};
show(0);
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--rgb-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-screen", type=int, default=PER_SCREEN)
    args = parser.parse_args()
    if args.per_screen < 1:
        parser.error("--per-screen phải từ 1 trở lên")

    parts, hidden = read_log(args.log)
    if not parts:
        raise SystemExit(f"Không có sản phẩm REVIEW nào trong {args.log}")
    pictures = {part.file: args.rgb_dir / f"{Path(part.file).stem}.png" for part in parts}
    if absent := [str(path) for path in pictures.values() if not path.exists()]:
        raise SystemExit(f"Thiếu {len(absent)} ảnh màu, ví dụ {absent[0]}")
    found = [(i, cut(load_rgb(pictures[parts[i].file]), spots)) for i, spots in tiles(parts)]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build_page(parts, split(found, args.per_screen), hidden), encoding="utf-8")
    print(f"{args.out}: {len(parts)} sản phẩm, {len(found)} ô; không đưa lên: {dict(hidden)}")


if __name__ == "__main__":
    main()
