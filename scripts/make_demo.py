"""Tạo ảnh động cho README: từng khung sáu sản phẩm, vòng khoanh và kết luận của chương trình C++.

Mỗi cảnh gồm hai con tốt và mỗi loại lỗi một con, chọn ngẫu nhiên với hạt giống cố định, không chọn
lại cho đẹp. Với cable_gland, mạng dùng cho cảnh chưa học con nào trong cảnh. Khung được ghép từ ảnh
quét từng con, không phải ảnh băng chuyền thật; ảnh màu được làm sáng thêm cho dễ nhìn.

Cần chạy evaluate_3d.py cho dowel, và train_network.py recheck cho cable_gland trước.

Ví dụ:
    python scripts/make_demo.py --out docs/images/demo.gif --video results/demo.mp4
"""

from __future__ import annotations

import argparse
import csv
import shutil
import statistics
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import tifffile
import yaml
from PIL import Image, ImageDraw, ImageFont

from inspect_dataset import DEFAULT_OUT_DIR, PROJECT_ROOT
from measure_speed import CELL, CELLS, environment
from train_network import read_index, split_halves
from visionqc import cpp_engine
from visionqc.baseline3d import Limits
from visionqc.frames import compose_frame, paint_frame
from visionqc.mvtec3d import load_rgb, load_xyz

SEED = 0
# (tên hiện ra, file cấu hình, nửa lỗi thật mà mạng chưa học; None: chỉ đo hình dạng)
SCENES = (
    ("cable glands", "cable_gland.yaml", "A"),
    ("cable glands", "cable_gland.yaml", "B"),
    ("wall plugs", "config.yaml", None),
)
RUNS = 3  # thời gian hiện ra là trung vị của chừng này lần đo
HEADER = 60  # pixel cho dòng tiêu đề
MERGE = 40  # pixel; các vòng cùng loại gần hơn mức này là cùng một chỗ
BRIGHTER = 1.25
COLOURS = {
    "OK": (34, 160, 75),
    "REVIEW": (205, 140, 10),
    "NG": (205, 45, 45),
    "UNMEASURABLE": (110, 110, 110),
}
RINGS = {"shape": (255, 60, 50), "appearance": (255, 214, 10)}
WHITE, GREY, ALARM = (255, 255, 255), (205, 205, 205), (255, 90, 80)
KEPT = (*COLOURS.values(), *RINGS.values(), WHITE, GREY, ALARM)  # không được đổi khi nén thành GIF
GIF_COLOURS = 96
TRUTH = {"thread": "thread damage", "combined": "several defects"}


def choose(names: dict[str, list[str]], seed) -> list[tuple[str, str, int]]:
    """Hai con tốt và mỗi loại lỗi một con, đã xáo trộn: (loại, tên ảnh, số góc vuông để xoay)."""
    rng = np.random.default_rng(seed)
    picked = []
    for kind in sorted(names):
        for stem in rng.choice(names[kind], 2 if kind == "good" else 1, replace=False):
            picked.append((kind, str(stem), int(rng.integers(4))))
    return [picked[i] for i in rng.permutation(len(picked))]


def marks(defects: list[dict]) -> list[dict]:
    """Bỏ các vòng nằm sát một vòng cùng loại nặng hơn; đầu vào đã xếp nặng nhất trước."""
    kept: list[dict] = []
    for new in defects:
        if all(
            new["kind"] != old["kind"]
            or np.hypot(new["row"] - old["row"], new["col"] - old["col"]) >= MERGE
            for old in kept
        ):
            kept.append(new)
    return kept


def caption(verdict: str, kind: str) -> tuple[str, bool]:
    """Sự thật ghi dưới kết luận, và có phải là lỗi bị sót không."""
    missed = verdict == "OK" and kind != "good"
    return f"{'missed' if missed else 'actually'}: {TRUTH.get(kind, kind)}", missed


def _write(paint: ImageDraw.ImageDraw, x: float, y: float, text: str, size: int, colour) -> None:
    # Viền tối để chữ vẫn đọc được khi vòng khoanh nằm đè lên chỗ đó.
    font = ImageFont.load_default(size)
    paint.text((x, y), text, font=font, fill=colour, anchor="mm", stroke_width=1, stroke_fill=(20, 20, 20))


def draw(
    picture: Image.Image, parts: list[dict], shown: int, title: str, truth: list[str] | None
) -> Image.Image:
    """Khung hình kèm tiêu đề và kết luận của ``shown`` sản phẩm đầu; ``truth`` là loại thật của từng ô."""
    image = Image.new("RGB", (picture.width, picture.height + HEADER), (22, 24, 28))
    image.paste(picture, (0, HEADER))
    paint = ImageDraw.Draw(image)
    _write(paint, image.width / 2, HEADER / 2, title, 27, (240, 240, 240))
    for part in parts[:shown]:
        for mark in marks(part["defects"]):
            x, y, r = mark["col"], mark["row"] + HEADER, 28 if mark["kind"] == "shape" else 35
            paint.ellipse((x - r, y - r, x + r, y + r), outline=RINGS[mark["kind"]], width=4)
        row, col = part["row"] // CELL, part["col"] // CELL
        x, y, verdict = (col + 0.5) * CELL, row * CELL + HEADER + 21, part["verdict"]
        half = paint.textlength(verdict, font=ImageFont.load_default(25)) / 2 + 16
        paint.rounded_rectangle((x - half, y - 18, x + half, y + 18), 9, fill=COLOURS[verdict])
        _write(paint, x, y, verdict, 25, WHITE)
        if truth is not None:
            text, missed = caption(verdict, truth[row * CELLS[1] + col])
            _write(paint, x, y + 29, text, 19, ALARM if missed else GREY)
    return image


def _few_colours(image: Image.Image) -> Image.Image:
    """Bảng màu nhỏ cho GIF, trong đó màu của nhãn và vòng khoanh được giữ nguyên."""
    own = GIF_COLOURS - len(KEPT)
    palette = Image.new("P", (1, 1))
    palette.putpalette([*image.quantize(own).getpalette()[: 3 * own], *(v for rgb in KEPT for v in rgb)])
    return image.quantize(palette=palette, dither=Image.Dither.NONE)


def save_gif(steps: list[tuple[Image.Image, int]], path: Path, width: int = 800) -> None:
    """Ghi các bước (ảnh, mili giây) thành ảnh động lặp mãi."""
    small = [
        _few_colours(image.resize((width, round(image.height * width / image.width)), Image.LANCZOS))
        for image, _ in steps
    ]
    small[0].save(
        path, save_all=True, append_images=small[1:], duration=[ms for _, ms in steps], loop=0, optimize=True
    )


def save_video(steps: list[tuple[Image.Image, int]], path: Path) -> None:
    with TemporaryDirectory(prefix="visionqc_") as name:
        lines = []
        for i, (image, ms) in enumerate(steps):
            image.save(Path(name) / f"{i:03}.png")
            lines += [f"file '{i:03}.png'", f"duration {ms / 1000}"]
        # ffmpeg bỏ qua thời gian của ảnh cuối nếu không nhắc lại tên nó.
        (Path(name) / "list.txt").write_text("\n".join([*lines, lines[-2]]))
        command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", Path(name) / "list.txt"]
        command += ["-vf", "fps=25,format=yuv420p", "-movflags", "+faststart", path]
        subprocess.run(list(map(str, command)), check=True)


def _inspect(model: Path, frame: Path, colour: bool) -> tuple[list[dict], float]:
    """Kết luận của từng sản phẩm và số giây, bằng mọi nhân như ở trạm."""
    log = frame.with_suffix(".csv")
    command = [cpp_engine.BINARY, "inspect", "--multi", "--model", model, "--log", log]
    command += ["--rgb-dir", frame.parent] if colour else []
    for _ in range(RUNS):
        done = subprocess.run(
            [str(word) for word in [*command, frame]], env=environment(), capture_output=True, text=True
        )
        if done.returncode not in range(4):
            raise RuntimeError(f"Chương trình C++ thoát với mã {done.returncode}:\n{done.stderr}")
    with log.open(newline="", encoding="utf-8") as file:
        rows = [cpp_engine._parse(row) for row in csv.DictReader(file)]
    count = CELLS[0] * CELLS[1]
    if len(rows) != RUNS * count:
        raise RuntimeError(f"Cần {count} sản phẩm trong khung, chương trình thấy {len(rows) / RUNS}")
    return rows[-count:], statistics.median(row["seconds"] for row in rows[::count])


def sources(config_name: str, half: str | None) -> tuple[Path, dict[str, list[str]], Path, Limits]:
    """Thư mục sản phẩm, tên ảnh thi theo loại, mô hình và giới hạn đo.

    Có ``half`` thì chỉ lấy các lỗi của nửa đó, kèm mô hình có mạng chưa học nửa đó.
    """
    config = yaml.safe_load((PROJECT_ROOT / "configs" / config_name).read_text(encoding="utf-8"))
    root = PROJECT_ROOT / config["dataset"]["root"]
    results, limits = DEFAULT_OUT_DIR / root.name, Limits(**config["inspection"])
    names = {
        kind.name: sorted(path.stem for path in (kind / "xyz").glob("*.tiff"))
        for kind in (root / "test").iterdir()
    }
    model = results / "inspector_cpp/model.yml.gz"
    if half:
        saved = read_index(results / "network/data")
        real = [*saved["groups"]["real"], *(n[5:] for n in saved["dropped"] if n.startswith("real/"))]
        own = split_halves(sorted(real), config["network"]["same_part"])["AB".index(half)]
        for kind in set(names) - {"good"}:
            names[kind] = [name.split("/")[1] for name in own if name.startswith(f"{kind}/")]
        model = results / f"network/half_{half}/model.yml.gz"
    return root, names, model, limits


def make_scene(index: int, folder: Path) -> list[tuple[Image.Image, int]]:
    """Các bước của một cảnh: khung trượt vào, chờ đúng thời gian đo, rồi hiện từng kết luận."""
    label, config_name, half = SCENES[index]
    root, names, model, limits = sources(config_name, half)
    scene = choose(names, (SEED, index))
    xyz, colour = (
        [load(root / "test" / kind / folder_name / f"{stem}{end}") for kind, stem, _ in scene]
        for load, folder_name, end in ((load_xyz, "xyz", ".tiff"), (load_rgb, "rgb", ".png"))
    )
    turns = [turn for _, _, turn in scene]
    frame, _ = compose_frame(xyz, CELLS, CELL, turns, limits=limits)
    painted = paint_frame(xyz, colour, CELLS, CELL, turns, limits=limits)
    path = folder / f"scene{index}.tiff"
    tifffile.imwrite(path, frame, photometric="rgb")
    Image.fromarray(painted).save(path.with_suffix(".png"))
    parts, seconds = _inspect(model, path, half is not None)
    parts.sort(key=lambda part: (part["row"] // CELL, part["col"] // CELL))
    truth = [kind for kind, _, _ in scene]
    print(f"Cảnh {index + 1}, {seconds:.2f} s:", [
        (f"{kind}/{stem}", part["verdict"]) for (kind, stem, _), part in zip(scene, parts)
    ])

    picture = Image.fromarray(np.clip(painted * BRIGHTER, 0, 255).astype(np.uint8))
    waiting, done = f"Inspecting 6 {label} ...", f"6 {label} inspected in {seconds:.1f} s on a laptop CPU"
    steps = []
    for left in (0.8, 0.6, 0.4, 0.25, 0.13, 0.05):
        moving = Image.new("RGB", picture.size)
        moving.paste(picture, (round(left * picture.width), 0))
        steps.append((draw(moving, [], 0, waiting, None), 70))
    steps.append((draw(picture, [], 0, waiting, None), round(1000 * seconds)))
    steps += [(draw(picture, parts, shown, done, None), 250) for shown in range(1, len(parts) + 1)]
    return [*steps, (draw(picture, parts, len(parts), done, truth), 3500)]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "docs/images/demo.gif")
    parser.add_argument("--video", type=Path, default=None, help="xuất thêm MP4, cần ffmpeg")
    args = parser.parse_args()

    with TemporaryDirectory(prefix="visionqc_") as name:
        steps = [step for i in range(len(SCENES)) for step in make_scene(i, Path(name))]
    save_gif(steps, args.out)
    print(f"{args.out}: {args.out.stat().st_size / 1e6:.1f} MB, {sum(ms for _, ms in steps) / 1000:.0f} s")
    if args.video and shutil.which("ffmpeg"):
        save_video(steps, args.video)
        print(f"{args.video}: {args.video.stat().st_size / 1e6:.1f} MB")
    elif args.video:
        print("Không có ffmpeg nên không xuất MP4")


if __name__ == "__main__":
    main()
