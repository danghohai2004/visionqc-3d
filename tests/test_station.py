"""Màn hình trạm: máy quyết con rõ ràng, người quyết con nghi ngờ, không con nào tự lọt qua."""

import csv
import json
import subprocess
import sys
import threading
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
