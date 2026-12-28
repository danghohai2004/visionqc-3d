"""Màn hình trực tiếp ở trạm: con nghi ngờ hiện ngay, người đứng trạm bấm Good hoặc Defective.

Đọc từng tên file XYZ từ đầu vào chuẩn, mỗi dòng một file, và chuyển cho chương trình C++ chạy
thường trực. Con rõ ràng thì máy tự quyết; con REVIEW nằm chờ cho tới khi có người trả lời, không
bao giờ tự được coi là tốt. Mỗi quyết định được ghi ngay vào decisions.csv: dòng cuối cùng của một
sản phẩm là quyết định đang có hiệu lực. Máy gạt hàng ở trạm thật sẽ đọc từ đây; phần đó chưa có.

Con đang chờ được cất kèm ảnh vào thư mục waiting/ của lần chạy, nên tắt trạm rồi bật lại vẫn được hỏi
tiếp. Chương trình C++ không trả lời một khung quá --timeout giây thì bị dừng và màn hình báo động.

Trang /conveyor vẽ thêm băng chuyền, cần gắp và các thùng cho dễ hình dung; những thứ đó là hình vẽ, còn
ảnh sản phẩm và kết luận là thật.

Trang chỉ mở được trên chính máy này. Ví dụ dùng dây chuyền giả: xem simulate_line.py.
"""

from __future__ import annotations

import argparse
import base64
import csv
import fcntl
import gzip
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from collections import Counter, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import IO

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from review_page import ERROR, GAIN, PROJECT_ROOT, Part, cut, tiles
from visionqc import cpp_engine
from visionqc.inspection import Verdict
from visionqc.mvtec3d import load_rgb

PAGE = Path(__file__).with_name("station.html")
CONVEYOR = Path(__file__).with_name("conveyor.html")
RECENT = 8  # số khung gần nhất mà trang băng chuyền còn hỏi được
CLOSE_UP = 560  # pixel, cạnh ảnh phóng to chỗ nghi ngờ
OVERVIEW = 900  # pixel, chiều rộng ảnh cả khung
DECISION = {
    Verdict.OK: "pass",
    Verdict.NG: "reject",
    Verdict.REVIEW: "hold",
    Verdict.UNMEASURABLE: "rescan",
    ERROR: "rescan",
}
# Giây cho một khung, kể cả lần nạp mô hình; khung nặng nhất đo được mất khoảng 8 giây trên một nhân.
TIMEOUT = 30.0
BROWSERS = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")  # cùng nhận --kiosk
ANSWERS = {"good": "pass", "defective": "reject"}
COLOURS = {"pass": (34, 160, 75), "reject": (205, 45, 45), "hold": (205, 140, 10), "rescan": (110, 110, 110)}


@dataclass
class Waiting:
    """Một sản phẩm đang chờ người xem."""

    id: int
    file: str
    part: str
    frame: int | None  # số thứ tự khung, cho trang băng chuyền; None: còn lại từ lần chạy trước
    since: float  # giờ đồng hồ, để còn đúng sau khi tắt bật
    close_ups: list[bytes]
    place: bytes | None  # cả khung, khoanh sản phẩm này
    saved: Path  # <lần chạy>/waiting/<số>.json, có mặt chừng nào sản phẩm còn chờ
    answer: str = field(default="")

    @property
    def decisions(self) -> Path:
        """Sổ của lần chạy đã đo sản phẩm này; tên file ảnh có thể được dùng lại ở lần chạy khác."""
        return self.saved.parent.parent / "decisions.csv"

    def save(self) -> None:
        text = json.dumps(
            {
                "file": self.file,
                "part": self.part,
                "since": self.since,
                "close_ups": [base64.b64encode(image).decode() for image in self.close_ups],
                "place": base64.b64encode(self.place).decode() if self.place else None,
            }
        )
        self.saved.parent.mkdir(exist_ok=True)
        draft = self.saved.with_suffix(".part")  # đổi tên sau cùng, nên không bao giờ có file viết dở
        with draft.open("w", encoding="utf-8") as file:
            file.write(text)
            _to_disk(file)
        draft.replace(self.saved)

    @classmethod
    def load(cls, saved: Path) -> Waiting:
        item = json.loads(saved.read_text(encoding="utf-8"))
        close_ups = [base64.b64decode(image) for image in item["close_ups"]]
        place = base64.b64decode(item["place"]) if item["place"] else None
        return cls(0, item["file"], item["part"], None, float(item["since"]), close_ups, place, saved)


def _to_disk(file: IO[str]) -> None:
    file.flush()
    os.fsync(file.fileno())


def _jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def overview(rgb: np.ndarray, rows: Sequence[Mapping[str, str]], focus: int | None = None) -> bytes:
    """Cả khung thu nhỏ: nhãn cho mọi sản phẩm, hoặc chỉ khung vuông quanh sản phẩm ``focus``."""
    image = Image.fromarray(np.clip(rgb * GAIN, 0, 255).astype(np.uint8))
    scale = OVERVIEW / image.width
    image = image.resize((OVERVIEW, round(image.height * scale)), Image.LANCZOS)
    paint, font = ImageDraw.Draw(image), ImageFont.load_default(22)
    for index, row in enumerate(rows):
        if not row["row"]:
            continue
        x, y = int(row["col"]) * scale, int(row["row"]) * scale
        if focus is None:
            half = paint.textlength(row["verdict"], font=font) / 2 + 10
            colour = COLOURS[DECISION[row["verdict"]]]
            paint.rounded_rectangle((x - half, y - 16, x + half, y + 16), 8, fill=colour)
            paint.text((x, y), row["verdict"], font=font, fill="white", anchor="mm")
        elif index == focus:
            paint.rectangle((x - 130, y - 130, x + 130, y + 130), outline=(255, 214, 10), width=6)
    return _jpeg(image)


class Station:
    """Trạng thái của trạm. Luồng đọc kết quả và các luồng trả lời trang web dùng chung một khoá."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.line = "running"  # running, stopped (hết ảnh), failed (chương trình C++ hỏng)
        self.frame: bytes | None = None
        self.frames = 0
        self._counts: Counter = Counter()
        self._queue: list[Waiting] = []
        self._last: Waiting | None = None  # câu trả lời gần nhất, để hoàn tác
        self._next = 1
        self._recent: deque[dict] = deque(maxlen=RECENT)  # khung vừa vào, kể cả khung đang đo
        self._changes: deque[dict] = deque(maxlen=50)  # câu trả lời của người và các lần hoàn tác
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as file:
            file.write("time,file,part,verdict,decision,by\n")
        self._claimed: list[IO[str]] = []  # khoá các lần chạy đang giữ; hệ điều hành tự thả khi trạm tắt
        self._claim(path)

    def _claim(self, decisions: Path) -> None:
        """Giữ một lần chạy cho riêng trạm này. BlockingIOError nếu trạm khác đang giữ."""
        file = decisions.open(encoding="utf-8")
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self._claimed.append(file)

    def adopt(self, runs: Path) -> int:
        """Nhận lại con còn chờ của các lần chạy trước trong ``runs``, con chờ lâu nhất đứng đầu."""
        found = []
        for decisions in runs.glob("*/decisions.csv"):
            files = list((decisions.parent / "waiting").glob("*.json"))
            if not files:
                continue
            try:
                self._claim(decisions)
            except BlockingIOError:
                continue  # trạm khác đang chạy và đang hỏi những con này
            for saved in files:
                try:
                    found.append(Waiting.load(saved))
                except (OSError, ValueError, KeyError, TypeError) as error:
                    print(f"Không đọc được con đang chờ {saved}: {error}", file=sys.stderr)
        found.sort(key=lambda item: item.since)
        with self._lock:
            for item in found:
                item.id = self._next
                self._next += 1
            self._queue[:0] = found
        return len(found)

    def _write(self, rows: Iterable[Sequence[str]], path: Path | None = None) -> None:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        with (path or self.path).open("a", newline="", encoding="utf-8") as file:
            csv.writer(file, lineterminator="\n").writerows([now, *row] for row in rows)
            _to_disk(file)

    def begin(self, rgb: np.ndarray | None) -> None:
        """Một khung vừa vào máy, chưa có kết quả; chỉ trang băng chuyền cần biết sớm như vậy."""
        picture = overview(rgb, []) if rgb is not None else None
        size = rgb.shape[:2] if rgb is not None else None
        with self._lock:
            number = self._recent[-1]["id"] + 1 if self._recent else 1
            self._recent.append({"id": number, "size": size, "picture": picture, "parts": None})

    def _changed(self, item: Waiting, decision: str) -> None:
        number = self._changes[-1]["n"] + 1 if self._changes else 1
        self._changes.append({"n": number, "frame": item.frame, "part": item.part, "decision": decision})

    def conveyor(self) -> dict:
        """Những gì trang băng chuyền cần: từng con nằm ở đâu trong khung và được quyết thế nào."""
        with self._lock:
            return {
                "line": self.line,
                "frames": [
                    {
                        "id": frame["id"],
                        "picture": frame["picture"] is not None,
                        "aspect": frame["size"][1] / frame["size"][0] if frame["size"] else 1.5,
                        "parts": frame["parts"],
                    }
                    for frame in self._recent
                ],
                "changes": list(self._changes),
            }

    def conveyor_picture(self, number: int) -> bytes | None:
        with self._lock:
            return next((frame["picture"] for frame in self._recent if frame["id"] == number), None)

    def add(self, rows: Sequence[Mapping[str, str]], rgb: np.ndarray | None) -> None:
        """Nhận kết quả của một khung; ``rows`` là các dòng log của chương trình C++."""
        if unknown := {row["verdict"] for row in rows} - set(DECISION):
            raise ValueError(f"Kết luận lạ: {sorted(unknown)}")
        if not self._recent or self._recent[-1]["parts"] is not None:
            self.begin(rgb)
        found = []
        for index, row in enumerate(rows):
            if row["verdict"] != Verdict.REVIEW:
                continue
            spots = [item.split(":")[:2] for item in row["defects"].split(";") if item]
            part = Part(row["file"], row["part"], tuple((int(r), int(c)) for r, c in spots))
            close_ups = [cut(rgb, group, CLOSE_UP) for _, group in tiles([part])] if rgb is not None else []
            place = overview(rgb, rows, index) if rgb is not None and len(rows) > 1 else None
            found.append((row, close_ups, place))
        frame = overview(rgb, rows) if rgb is not None else None
        with self._lock:
            belt = self._recent[-1]
            height, width = belt["size"] or (1, 1)
            belt["parts"] = [
                {
                    "part": row["part"],
                    "x": int(row["col"]) / width if row["col"] and belt["size"] else None,
                    "y": int(row["row"]) / height if row["row"] and belt["size"] else None,
                    "decision": DECISION[row["verdict"]],
                }
                for row in rows
            ]
            waiting = []
            for row, close_ups, place in found:
                saved = self.path.parent / f"waiting/{self._next}.json"
                item = Waiting(
                    self._next, row["file"], row["part"], belt["id"], time.time(), close_ups, place, saved
                )
                item.save()  # trước khi ghi sổ: thà hỏi thừa còn hơn có con "hold" mà không ai được hỏi
                waiting.append(item)
                self._next += 1
            self._write(
                (row["file"], row["part"], row["verdict"], DECISION[row["verdict"]], "machine") for row in rows
            )
            for row in rows:
                if row["verdict"] != Verdict.REVIEW:
                    self._counts[DECISION[row["verdict"]]] += 1
            self._queue += waiting
            self.frame = frame or self.frame
            self.frames += 1

    def answer(self, number: int, answer: str) -> bool:
        """Ghi câu trả lời. False nếu sản phẩm này không còn chờ, ví dụ khi bấm hai lần."""
        if answer not in ANSWERS:
            raise ValueError(f"Câu trả lời lạ: {answer}")
        with self._lock:
            item = next((item for item in self._queue if item.id == number), None)
            if item is None:
                return False
            item.answer = ANSWERS[answer]
            self._write([(item.file, item.part, Verdict.REVIEW, item.answer, "person")], item.decisions)
            item.saved.unlink(missing_ok=True)
            self._queue.remove(item)
            self._counts[item.answer] += 1
            self._changed(item, item.answer)
            self._last = item
            return True

    def undo(self) -> bool:
        """Đưa sản phẩm vừa trả lời trở lại đầu hàng chờ; chỉ lùi được một bước."""
        with self._lock:
            if self._last is None:
                return False
            item, self._last = self._last, None
            item.save()
            self._write([(item.file, item.part, Verdict.REVIEW, "hold", "person")], item.decisions)
            self._counts[item.answer] -= 1
            self._queue.insert(0, item)
            self._changed(item, "hold")
            return True

    def state(self) -> dict:
        with self._lock:
            now = time.time()
            return {
                "line": self.line,
                "frames": self.frames,
                "passed": self._counts["pass"],
                "rejected": self._counts["reject"],
                "rescan": self._counts["rescan"],
                "waiting": len(self._queue),
                "can_undo": self._last is not None,
                "queue": [
                    {
                        "id": item.id,
                        "file": Path(item.file).name,
                        "part": item.part,
                        "seconds": max(0, round(now - item.since)),
                        "earlier": item.frame is None,
                        "images": len(item.close_ups),
                        "place": item.place is not None,
                    }
                    for item in self._queue[:2]  # trang chỉ cần con đang xem và con kế tiếp
                ],
            }

    def picture(self, number: int, name: str) -> bytes | None:
        with self._lock:
            item = next((item for item in self._queue if item.id == number), None)
        if item is None:
            return None
        if name == "place":
            return item.place
        return item.close_ups[int(name)] if name.isdigit() and int(name) < len(item.close_ups) else None


def has_network(model: Path) -> bool:
    """Mô hình có mạng nhìn ảnh màu không; phần đầu file ghi điều này trước các mẫu tham chiếu."""
    with gzip.open(model, "rt", encoding="utf-8") as file:
        for line in file:
            if line.startswith(("appearance:", "templates:")):
                return line.startswith("appearance:")
    return False


def run_line(
    station: Station,
    scans: Iterable[str],
    model: Path,
    rgb_dir: Path,
    log: Path,
    multi: bool,
    limit: float = TIMEOUT,
) -> None:
    """Đưa từng file cho chương trình C++ và chuyển kết quả vào trạm, tới khi hết file."""
    process = None
    try:
        command = [cpp_engine.BINARY, "inspect", "--stdin", "--model", model, "--log", log]
        command += ["--multi"] if multi else []
        command += ["--rgb-dir", rgb_dir] if has_network(model) else []
        process = subprocess.Popen(
            [str(word) for word in command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
        seen = 0  # số dòng log đã đọc
        for scan in map(str.strip, scans):
            if not scan:
                continue
            watchdog = threading.Timer(limit, process.kill)  # bị treo thì vòng chờ bên dưới không tự thoát
            watchdog.daemon = True
            watchdog.start()
            process.stdin.write(scan + "\n")
            process.stdin.flush()
            try:
                rgb = load_rgb(rgb_dir / f"{Path(scan).stem}.png")
            except (OSError, ValueError) as error:
                print(f"Không có ảnh màu để hiện cho {scan}: {error}", file=sys.stderr)
                rgb = None
            station.begin(rgb)
            answered = any(line.startswith("DONE  ") for line in process.stdout)
            watchdog.cancel()
            if not answered:
                raise RuntimeError(f"Chương trình C++ đã dừng, hoặc không trả lời {scan} trong {limit:g} giây")
            with log.open(newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))[seen:]
            seen += len(rows)
            station.add(rows, rgb)
        station.line = "stopped"
    except Exception as error:  # luồng nền: lỗi gì cũng phải hiện lên màn hình, không được im lặng
        print(f"Dây chuyền dừng vì lỗi: {error}", file=sys.stderr)
        station.line = "failed"
    finally:
        if process:
            process.stdin.close()
            process.wait()


def make_server(station: Station, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_) -> None:
            pass

        def _reply(self, status: int, body: bytes = b"", kind: str = "application/json") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _from_here(self) -> bool:
            """Chặn trang web lạ trỏ tên miền của nó về máy này để đọc hoặc trả lời thay người xem."""
            allowed = self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")
            if not allowed:
                self._reply(403)
            return allowed

        def do_GET(self) -> None:
            if not self._from_here():
                return
            match self.path.split("?")[0].strip("/").split("/"):
                case [""]:
                    self._reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
                case ["state"]:
                    self._reply(200, json.dumps(station.state()).encode())
                case ["conveyor"]:
                    self._reply(200, CONVEYOR.read_bytes(), "text/html; charset=utf-8")
                case ["conveyor", "state"]:
                    self._reply(200, json.dumps(station.conveyor()).encode())
                case ["conveyor", number] if number.isdigit() and (
                    picture := station.conveyor_picture(int(number))
                ):
                    self._reply(200, picture, "image/jpeg")
                case ["frame"] if station.frame:
                    self._reply(200, station.frame, "image/jpeg")
                case ["image", number, name] if number.isdigit() and (
                    picture := station.picture(int(number), name)
                ):
                    self._reply(200, picture, "image/jpeg")
                case _:
                    self._reply(404)

        def do_POST(self) -> None:
            if not self._from_here():
                return
            try:
                # Trang lạ không gửi được kiểu này nếu trình duyệt chưa hỏi phép máy chủ.
                if self.headers.get("Content-Type") != "application/json":
                    raise ValueError("cần application/json")
                body = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 1000)))
                if self.path == "/undo":
                    done = station.undo()
                elif self.path == "/answer":
                    done = station.answer(body["id"], body["answer"])
                else:
                    return self._reply(404)
            except (ValueError, KeyError, TypeError):
                return self._reply(400)
            self._reply(200 if done else 409)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def kiosk_command(url: str, profile: Path) -> list[str]:
    """Lệnh mở trang toàn màn hình, không có thanh địa chỉ.

    ``profile`` là hồ sơ trình duyệt riêng; thiếu nó, trình duyệt đang mở sẵn chỉ thêm một tab thường.
    """
    browser = next(filter(None, map(shutil.which, BROWSERS)), None)
    if browser is None:
        raise FileNotFoundError(f"--kiosk cần một trong các trình duyệt: {', '.join(BROWSERS)}")
    # Kho mật khẩu của hệ điều hành chưa mở khoá thì trình duyệt đứng chờ ở màn hình trắng; trang này
    # không cần mật khẩu nào.
    options = ["--kiosk", f"--user-data-dir={profile}", "--no-first-run", "--password-store=basic"]
    return [browser, *options, url]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--rgb-dir", type=Path, required=True, help="ảnh màu <tên file XYZ>.png")
    parser.add_argument("--multi", action="store_true", help="mỗi ảnh có nhiều sản phẩm")
    parser.add_argument("--out", type=Path, default=None, help="mặc định results/station/<giờ bắt đầu>")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--conveyor", action="store_true", help="mở trang vẽ băng chuyền")
    parser.add_argument("--timeout", type=float, default=TIMEOUT, help="giây chờ kết quả của một khung")
    screen = parser.add_mutually_exclusive_group()
    screen.add_argument("--no-browser", action="store_true")
    screen.add_argument("--kiosk", action="store_true", help="mở toàn màn hình; Alt+F4 để đóng")
    args = parser.parse_args()
    if not args.model.exists():
        parser.error(f"không có mô hình {args.model}")
    if not args.timeout > 0:
        parser.error("--timeout phải lớn hơn 0")
    if args.kiosk:
        try:  # biết ngay từ đầu, trước khi dây chuyền chạy
            kiosk_command("", Path())
        except FileNotFoundError as error:
            parser.error(str(error))

    out = args.out or PROJECT_ROOT / "results/station" / f"{datetime.now():%Y%m%d-%H%M%S}"
    station = Station(out / "decisions.csv")
    if earlier := station.adopt(out.parent):
        print(f"{earlier} sản phẩm còn chờ từ lần chạy trước, được hỏi đầu tiên.", file=sys.stderr)
    server = make_server(station, args.port)
    work = (station, sys.stdin, args.model, args.rgb_dir, out / "log.csv", args.multi, args.timeout)
    threading.Thread(target=run_line, args=work, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}" + ("/conveyor" if args.conveyor else "")
    print(f"Mở {url} để xem. Quyết định ghi vào {station.path}. Ctrl+C để dừng.", file=sys.stderr)
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # bị tắt kiểu nào cũng đóng trình duyệt
    with TemporaryDirectory(prefix="visionqc_", ignore_cleanup_errors=True) as profile:
        kiosk = None
        if args.kiosk:
            kiosk = subprocess.Popen(kiosk_command(url, Path(profile)), stderr=subprocess.DEVNULL)
        elif not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        if kiosk:
            kiosk.terminate()
            kiosk.wait()
    if left := station.state()["waiting"]:
        print(f"Còn {left} sản phẩm chưa có người xem; lần chạy sau sẽ hỏi lại.", file=sys.stderr)


if __name__ == "__main__":
    main()
