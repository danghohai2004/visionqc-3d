"""Màn hình trạm: máy quyết con rõ ràng, người quyết con nghi ngờ, không con nào tự lọt qua."""

import csv
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from visionqc import cpp_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import station  # noqa: E402


def row(verdict: str, part: str = "", defects: str = "", file: str = "a.tiff") -> dict:
    return {"file": file, "part": part, "row": "50", "col": "60", "verdict": verdict, "defects": defects}


@pytest.fixture
def line(tmp_path):
    return station.Station(tmp_path / "decisions.csv")


def decisions(line) -> list[tuple[str, str, str]]:
    with line.path.open(newline="", encoding="utf-8") as file:
        return [(item["part"], item["decision"], item["by"]) for item in csv.DictReader(file)]


PICTURE = np.full((200, 200, 3), 90, np.uint8)
FRAME = [row("OK", "1"), row("NG", "2", "50:60:2.000:3.00:shape"), row("REVIEW", "3", "50:60:0.800:3.00:shape")]


def test_only_the_doubtful_part_waits_for_a_person(line) -> None:
    line.add(FRAME, PICTURE)

    state = line.state()
    assert (state["passed"], state["rejected"], state["waiting"]) == (1, 1, 1)
    assert [part["part"] for part in state["queue"]] == ["3"]
    assert decisions(line) == [("1", "pass", "machine"), ("2", "reject", "machine"), ("3", "hold", "machine")]


@pytest.mark.parametrize("answer, decision", [("good", "pass"), ("defective", "reject")])
def test_the_answer_is_written_at_once(line, answer, decision) -> None:
    line.add(FRAME, PICTURE)

    assert line.answer(line.state()["queue"][0]["id"], answer)

    assert decisions(line)[-1] == ("3", decision, "person")
    assert line.state()["queue"] == []


def test_a_second_tap_does_not_judge_the_next_part(line) -> None:
    line.add([row("REVIEW", "1"), row("REVIEW", "2")], PICTURE)
    first = line.state()["queue"][0]["id"]

    assert line.answer(first, "good")
    assert not line.answer(first, "good")

    assert [part["part"] for part in line.state()["queue"]] == ["2"]


def test_undo_puts_the_last_part_back_in_front(line) -> None:
    line.add([row("REVIEW", "1"), row("REVIEW", "2")], PICTURE)
    line.answer(line.state()["queue"][0]["id"], "good")

    assert line.undo()
    assert not line.undo()

    assert [part["part"] for part in line.state()["queue"]] == ["1", "2"]
    assert line.state()["passed"] == 0
    assert decisions(line)[-1] == ("1", "hold", "person")


@pytest.mark.parametrize("verdict", ["UNMEASURABLE", "ERROR"])
def test_a_part_that_could_not_be_measured_never_passes(line, verdict) -> None:
    line.add([row(verdict)], None)

    assert (line.state()["passed"], line.state()["rescan"]) == (0, 1)
    assert decisions(line) == [("", "rescan", "machine")]


def test_a_doubtful_part_without_a_picture_still_waits(line) -> None:
    line.add([row("REVIEW", "1", "50:60:0.800:3.00:shape")], None)

    assert line.state()["queue"][0]["images"] == 0


def test_unknown_words_are_refused(line) -> None:
    line.add([row("REVIEW", "1")], PICTURE)

    with pytest.raises(ValueError):
        line.answer(line.state()["queue"][0]["id"], "maybe")
    with pytest.raises(ValueError):
        line.add([row("FINE", "1")], PICTURE)


def restarted(tmp_path, name: str) -> tuple[station.Station, int]:
    again = station.Station(tmp_path / name / "decisions.csv")
    return again, again.adopt(tmp_path)


def test_a_restart_asks_again_about_the_parts_still_waiting(tmp_path) -> None:
    first = station.Station(tmp_path / "1/decisions.csv")
    first.add([*FRAME, row("REVIEW", "4", "50:60:0.800:3.00:shape")], PICTURE)
    picture = first.picture(first.state()["queue"][1]["id"], "0")
    first.answer(first.state()["queue"][0]["id"], "good")
    del first  # tắt trạm: khoá của lần chạy này được thả

    again, count = restarted(tmp_path, "2")

    waiting = again.state()["queue"]
    assert (count, [(part["part"], part["earlier"]) for part in waiting]) == (1, [("4", True)])
    assert again.picture(waiting[0]["id"], "0") == picture
    # Câu trả lời ghi vào sổ của lần chạy đã đo con này: tên file có thể được dùng lại ở lần sau.
    assert again.answer(waiting[0]["id"], "defective")
    with (tmp_path / "1/decisions.csv").open(newline="", encoding="utf-8") as file:
        assert [(r["part"], r["decision"]) for r in csv.DictReader(file)][-1] == ("4", "reject")
    assert decisions(again) == []
    del again
    assert restarted(tmp_path, "3")[1] == 0


def test_an_undone_answer_also_survives_a_restart(tmp_path) -> None:
    first = station.Station(tmp_path / "1/decisions.csv")
    first.add(FRAME, PICTURE)
    first.answer(first.state()["queue"][0]["id"], "good")
    first.undo()
    del first

    assert restarted(tmp_path, "2")[1] == 1


def test_parts_of_a_station_that_is_still_running_are_left_alone(tmp_path) -> None:
    first = station.Station(tmp_path / "1/decisions.csv")
    first.add(FRAME, PICTURE)

    assert restarted(tmp_path, "2")[1] == 0
    assert first.state()["waiting"] == 1


def test_parts_left_from_before_come_first_oldest_in_front(tmp_path) -> None:
    for name in ("1", "2"):
        old = station.Station(tmp_path / name / "decisions.csv")
        old.add([row("REVIEW", name)], PICTURE)
        del old
    again, _ = restarted(tmp_path, "3")
    again.add([row("REVIEW", "new")], PICTURE)

    queue = again.state()["queue"]
    assert [part["part"] for part in queue] == ["1", "2"]
    for part in queue:
        again.answer(part["id"], "good")
    assert [(p["part"], p["earlier"]) for p in again.state()["queue"]] == [("new", False)]


def test_a_damaged_saved_part_is_reported_and_does_not_stop_the_station(tmp_path, capsys) -> None:
    first = station.Station(tmp_path / "1/decisions.csv")
    first.add(FRAME, PICTURE)
    del first
    (tmp_path / "1/waiting/99.json").write_text("{", encoding="utf-8")

    assert restarted(tmp_path, "2")[1] == 1
    assert "99.json" in capsys.readouterr().err


def test_conveyor_sees_a_frame_before_its_answers(line) -> None:
    line.begin(PICTURE)
    frame = line.conveyor()["frames"][0]
    assert (frame["parts"], frame["picture"]) == (None, True)

    line.add(FRAME, PICTURE)

    frames = line.conveyor()["frames"]
    assert [part["decision"] for part in frames[0]["parts"]] == ["pass", "reject", "hold"]
    assert (frames[0]["parts"][0]["x"], frames[0]["parts"][0]["y"]) == (60 / 200, 50 / 200)
    assert len(frames) == 1


def test_conveyor_hears_every_answer_and_undo(line) -> None:
    line.add(FRAME, PICTURE)
    line.answer(line.state()["queue"][0]["id"], "defective")
    line.undo()

    changes = line.conveyor()["changes"]
    assert [(item["frame"], item["part"], item["decision"]) for item in changes] == [
        (1, "3", "reject"),
        (1, "3", "hold"),
    ]
    assert changes[0]["n"] < changes[1]["n"]


def test_conveyor_shows_a_part_that_was_never_located(line) -> None:
    line.add([{**row("UNMEASURABLE"), "row": "", "col": ""}], None)

    frame = line.conveyor()["frames"][0]
    assert frame["parts"] == [{"part": "", "x": None, "y": None, "decision": "rescan"}]
    assert not frame["picture"]


def test_kiosk_opens_full_screen_apart_from_the_users_browser(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(station.shutil, "which", lambda name: "/bin/edge" if name == "microsoft-edge" else None)

    command = station.kiosk_command("http://127.0.0.1:1", tmp_path)

    # Không có hồ sơ riêng thì trình duyệt đang mở sẽ nhận trang này như một tab thường.
    assert command[0] == "/bin/edge"
    assert {"--kiosk", f"--user-data-dir={tmp_path}"} <= set(command)
    # Máy tự đăng nhập chưa mở kho mật khẩu của hệ điều hành; chờ nó thì trang đứng mãi ở màn hình trắng.
    assert "--password-store=basic" in command
    assert command[-1] == "http://127.0.0.1:1"


def test_kiosk_without_a_suitable_browser_is_refused(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(station.shutil, "which", lambda name: None)

    with pytest.raises(FileNotFoundError):
        station.kiosk_command("http://127.0.0.1:1", tmp_path)


@pytest.mark.skipif(
    not cpp_engine.BINARY.exists(), reason="chưa build chương trình C++ (xem README)"
)
def test_from_scan_to_answer_through_the_page(tmp_path) -> None:
    subprocess.run([cpp_engine.BINARY, "demo", tmp_path], check=True, capture_output=True)
    names = ["good", "shallow_dent", "deep_dent", "empty_tray"]
    for name in names:
        Image.fromarray(PICTURE).save(tmp_path / f"{name}.png")
    line = station.Station(tmp_path / "decisions.csv")
    scans = [str(tmp_path / f"{name}.tiff") for name in [*names, "missing"]]
    station.run_line(line, scans, tmp_path / "model.yml.gz", tmp_path, tmp_path / "log.csv", multi=False)
    server = station.make_server(line, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"

    def get(path):
        with urllib.request.urlopen(url + path) as reply:
            return reply.read()

    def post(path, body, **headers):
        headers = {"Content-Type": "application/json", **headers}
        request = urllib.request.Request(url + path, json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(request) as reply:
                return reply.status
        except urllib.error.HTTPError as error:
            return error.code

    try:
        assert b"Defective" in get("/")
        state = json.loads(get("/state"))
        assert (state["passed"], state["rejected"], state["waiting"], state["rescan"]) == (1, 1, 1, 2)
        assert state["line"] == "stopped"
        waiting = state["queue"][0]
        assert waiting["file"] == "shallow_dent.tiff"
        assert get(f"/image/{waiting['id']}/0").startswith(b"\xff\xd8")  # JPEG
        assert get("/frame").startswith(b"\xff\xd8")
        assert b"Conveyor" in get("/conveyor")
        frames = json.loads(get("/conveyor/state"))["frames"]
        assert [frame["parts"][0]["decision"] for frame in frames[:4]] == ["pass", "hold", "reject", "rescan"]
        assert get(f"/conveyor/{frames[0]['id']}").startswith(b"\xff\xd8")
        answer = {"id": waiting["id"], "answer": "defective"}
        # Trang web khác mở trên cùng máy không được trả lời thay người xem.
        assert post("/answer", answer, **{"Content-Type": "text/plain"}) == 400
        assert post("/answer", answer, Host="evil.example") == 403
        assert post("/answer", {"id": waiting["id"], "answer": "maybe"}) == 400
        assert post("/answer", answer) == 200
        assert post("/answer", answer) == 409
        assert json.loads(get("/state"))["rejected"] == 2
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.skipif(
    not cpp_engine.BINARY.exists(), reason="chưa build chương trình C++ (xem README)"
)
def test_a_dead_inspector_is_shown_not_hidden(tmp_path, line) -> None:
    station.run_line(line, ["a.tiff"], tmp_path / "no-model.yml.gz", tmp_path, tmp_path / "log.csv", False)

    assert line.state()["line"] == "failed"


def test_an_inspector_that_hangs_is_stopped_and_shown(monkeypatch, tmp_path, line) -> None:
    fake = tmp_path / "hangs.sh"
    fake.write_text("#!/bin/sh\nread name\nexec sleep 20\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setattr(cpp_engine, "BINARY", fake)
    monkeypatch.setattr(station, "has_network", lambda model: False)
    start = time.monotonic()

    station.run_line(line, ["a.tiff"], tmp_path, tmp_path, tmp_path / "log.csv", False, limit=0.5)

    assert line.state()["line"] == "failed"
    assert time.monotonic() - start < 10
