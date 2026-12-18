"""Сборщик данных RCON: белый список, ротация файлов, прогон против фейкового сервера."""

import base64
import gzip
import importlib.util
import json
import socket
import struct
import threading
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools" / "rcon_collector"
KEY = b"secret-key"
PASSWORD = "hunter2-test-password"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + ".py"))
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


collect = load("collect")
summarize = load("summarize")


def xor(data: bytes) -> bytes:
    return bytes(b ^ KEY[i % len(KEY)] for i, b in enumerate(data))


class FakeServer:
    """Минимальный RCON v2: рукопожатие, вход и несколько читающих команд."""

    def __init__(self, drop_first_after: int = 0) -> None:
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port: int = self.sock.getsockname()[1]
        self.seen: list[tuple[str, Any]] = []
        self.connections = 0
        self.drop_first_after = drop_first_after
        self.requests = 0
        self.session: dict[str, Any] = {
            "mapId": "foy_conquest_day",
            "gameMode": "Conquest",
            "alliedScore": 0,
            "axisScore": 0,
            "alliedMorale": 1000,
            "axisMorale": 990,
            "remainingMatchTime": 3000,
            "playerCount": 2,
        }
        self.log: list[dict[str, str]] = [{"timestamp": "t1", "message": "KILL: a"}]
        self.log_garbage = False
        self.players_status = 200
        self.player_name = "a"
        self.stall_next_log = False
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self.handle, args=(conn, self.connections), daemon=True).start()

    def handle(self, conn: socket.socket, number: int) -> None:
        keyed = False
        count = 0
        try:
            while True:
                head = self.read(conn, 12)
                _, rid, length = struct.unpack("<III", head)
                raw = self.read(conn, length)
                request = json.loads((xor(raw) if keyed else raw).decode())
                name, body = request["Name"], request["ContentBody"]
                self.seen.append((name, body))
                count += 1
                if number == 1 and self.drop_first_after and count > self.drop_first_after:
                    return
                code, content = self.answer(name, body)
                if name == "GetAdminLog" and self.stall_next_log:
                    self.stall_next_log = False
                    conn.sendall(struct.pack("<III", 0xDE450508, rid, 500))  # заголовок без тела
                    time.sleep(5)
                    return
                reply = json.dumps(
                    {"statusCode": code, "statusMessage": "OK", "contentBody": content}
                )
                data = xor(reply.encode()) if keyed else reply.encode()
                conn.sendall(struct.pack("<III", 0xDE450508, rid, len(data)) + data)
                keyed = keyed or name == "ServerConnect"
        except (OSError, ConnectionError):
            return
        finally:
            conn.close()

    @staticmethod
    def read(conn: socket.socket, size: int) -> bytes:
        data = b""
        while len(data) < size:
            chunk = conn.recv(size - len(data))
            if not chunk:
                raise ConnectionError
            data += chunk
        return data

    def answer(self, name: str, body: str) -> tuple[int, str]:
        if name == "ServerConnect":
            return 200, base64.b64encode(KEY).decode()
        if name == "Login":
            return (200, "token") if body == PASSWORD else (401, "")
        self.requests += 1
        if name == "GetServerInformation":
            kind = json.loads(body)["Name"]
            if kind == "session":
                return 200, json.dumps(self.session)
            if kind == "players":
                if self.players_status != 200:
                    return self.players_status, "internal error"
                player = {
                    "iD": "1",
                    "name": self.player_name,
                    "eosId": "SECRET-EOS",
                    "worldPosition": {"x": 1.0, "y": 2.0, "z": 3.0},
                }
                lost = {"iD": "2", "name": "b", "worldPosition": {"x": 0, "y": 0, "z": 0}}
                return 200, json.dumps({"players": [player, lost]})
            return 200, json.dumps({"kind": kind})
        if name == "GetAdminLog":
            if self.log_garbage:
                return 200, "not json {"
            return 200, json.dumps({"entries": self.log})
        return 200, json.dumps({"ok": name})


def test_whitelist_allows_reading_only() -> None:
    collect.check_allowed("GetServerInformation", "players")
    collect.check_allowed("GetAdminLog", "")
    collect.check_allowed("GetClientReferenceData", "SetSectorLayout")
    for command, arg in [
        ("SetVip", ""),
        ("GetClientReferenceData", "RemoveVip"),
        ("GetServerInformation", "vipplayers"),
        ("KickPlayer", "x"),
    ]:
        with pytest.raises(collect.NotAllowedError):
            collect.check_allowed(command, arg)


def test_hourly_writer_rotates_and_appends(tmp_path: Path) -> None:
    writer = collect.HourlyWriter(str(tmp_path))
    base = time.mktime(time.strptime("2026-12-18 10:30", "%Y-%m-%d %H:%M"))
    writer.write({"n": 1}, base)
    writer.write({"n": 2}, base + 3600)
    writer.close()
    again = collect.HourlyWriter(str(tmp_path))
    again.write({"n": 3}, base)
    again.close()
    files = sorted(p.name for p in tmp_path.glob("*.jsonl.gz"))
    assert len(files) == 2
    with gzip.open(tmp_path / files[0], "rt") as f:
        first = f.read().splitlines()
    assert [json.loads(x)["n"] for x in first] == [1, 3]


def test_deduper_and_private_fields() -> None:
    dedupe = collect.LogDeduper()
    entries = [{"timestamp": "1", "message": "a"}, {"timestamp": "2", "message": "b"}]
    assert len(dedupe.fresh(entries)) == 2
    assert dedupe.fresh([*entries, {"timestamp": "3", "message": "c"}]) == [
        {"timestamp": "3", "message": "c"}
    ]
    twin = {"timestamp": "4", "message": "KILL: x"}
    assert dedupe.fresh([twin]) == [twin]
    assert dedupe.fresh([twin, twin]) == [twin]  # второе такое же убийство в ту же секунду
    assert dedupe.fresh([twin, twin]) == []
    body = {"players": [{"iD": "1", "eosId": "x"}]}
    cleaned = collect.strip_private("GetServerInformation", "players", body)
    assert "eosId" not in cleaned["players"][0]


def run_collector(server: FakeServer, out: Path, seconds: float, password: str = PASSWORD) -> Any:
    args = collect.parse_args(
        [
            "--host",
            "127.0.0.1",
            "--port",
            str(server.port),
            "--out",
            str(out),
            "--session-every",
            "0.1",
            "--players-every",
            "0.1",
            "--log-every",
            "0.2",
            "--static-every",
            "0.5",
        ]
    )
    collector = collect.Collector(args, password)
    thread = threading.Thread(target=collector.run)
    thread.start()
    time.sleep(seconds)
    collector.stop = True
    thread.join(timeout=15)
    assert not thread.is_alive()
    return collector


def run_scripted(server: FakeServer, out: Path, steps: list[Any]) -> Any:
    """Каждый шаг: подождать секунду-две и что-то поменять на сервере."""
    args = collect.parse_args(
        [
            "--host",
            "127.0.0.1",
            "--port",
            str(server.port),
            "--out",
            str(out),
            "--session-every",
            "0.1",
            "--players-every",
            "0.1",
            "--log-every",
            "0.1",
            "--static-every",
            "50",
        ]
    )
    collector = collect.Collector(args, PASSWORD)
    thread = threading.Thread(target=collector.run)
    thread.start()
    for step in steps:
        time.sleep(1.2)
        step()
    time.sleep(1.2)
    collector.stop = True
    thread.join(timeout=15)
    assert not thread.is_alive()
    return collector


def match_events(out: Path) -> list[dict[str, Any]]:
    lines = (out / "events.jsonl").read_text().splitlines()
    return [e for e in map(json.loads, lines) if e["event"] == "match"]


def test_each_match_gets_its_own_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(collect, "SPLIT_DEBOUNCE", 0.5)
    server = FakeServer()
    out = tmp_path / "data"

    def next_map() -> None:
        server.session = {**server.session, "mapId": "tobruk_warfare", "gameMode": "Warfare"}

    def restart_from_panel() -> None:
        server.log = [*server.log, {"timestamp": "t9", "message": "MATCH START TOBRUK Warfare"}]

    run_scripted(server, out, [next_map, restart_from_panel])
    events = match_events(out)
    assert [e["map"] for e in events] == ["foy_conquest_day", "tobruk_warfare", "tobruk_warfare"]
    assert events[1]["reason"] == "map or mode changed"
    assert events[2]["reason"].startswith("log: MATCH START")
    files = sorted(p.name for p in out.glob("*.jsonl.gz"))
    assert len(files) == 3
    assert "foy_conquest_day-Conquest" in files[0]
    assert "tobruk_warfare-Warfare" in files[2]


def test_remaining_time_jump_means_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(collect, "SPLIT_DEBOUNCE", 0.5)
    server = FakeServer()
    out = tmp_path / "data"
    server.session = {**server.session, "remainingMatchTime": 100}

    def restart() -> None:
        server.session = {**server.session, "remainingMatchTime": 5400}

    run_scripted(server, out, [restart])
    assert [e["reason"] for e in match_events(out)][1:] == ["remaining time jumped up"]


def test_identical_log_lines_are_all_kept(tmp_path: Path) -> None:
    server = FakeServer()
    twin = {"timestamp": "t5", "message": "KILL: x -> y with MP40"}
    server.log = [twin, twin]
    out = tmp_path / "data"
    run_scripted(server, out, [])
    records = summarize.read_records(str(out))
    lines = [e for r in records if r["c"] == "GetAdminLogNew" for e in r["b"]]
    assert len(lines) == 2


def test_full_run_survives_dropped_connection(tmp_path: Path) -> None:
    server = FakeServer(drop_first_after=8)
    out = tmp_path / "data"
    run_collector(server, out, 5)

    assert server.connections >= 2
    sent = {name for name, _ in server.seen} - {"ServerConnect", "Login"}
    assert sent <= {
        "GetServerInformation",
        "GetAdminLog",
        "GetClientReferenceData",
        "GetDisplayableCommands",
    }
    kinds = [json.loads(b)["Name"] for n, b in server.seen if n == "GetServerInformation"]
    assert {"session", "players", "serverconfig", "mapsequence"} <= set(kinds)

    records = list(summarize.read_records(str(out)))
    commands = {(r["c"], r["a"]) for r in records}
    assert ("GetClientReferenceData", "SetSectorLayout") in commands
    assert ("GetClientReferenceData", "AddMapToRotation") in commands
    players = next(r for r in records if r["a"] == "players")
    assert "eosId" not in players["b"]["players"][0]
    assert sum(1 for r in records if r["c"] == "GetAdminLogNew") == 1  # повторы окон отброшены
    assert sum(1 for r in records if r["a"] == "window") > 3  # окна сохранены целиком

    events = [json.loads(x) for x in (out / "events.jsonl").read_text().splitlines()]
    names = [e["event"] for e in events]
    assert "connection_error" in names
    assert names.count("connected") >= 2
    assert any(e["event"] == "match" and e["mode"] == "Conquest" for e in events)
    assert json.loads((out / "status.json").read_text())["modes_seen"] == {"Conquest": 1}


def test_password_is_never_written(tmp_path: Path) -> None:
    server = FakeServer()
    out = tmp_path / "data"
    run_collector(server, out, 1.5)
    for path in out.iterdir():
        if path.suffix == ".gz":
            with gzip.open(path) as f:
                data = f.read()
        else:
            data = path.read_bytes()
        assert PASSWORD.encode() not in data
        assert b"SECRET-EOS" not in data


def test_wrong_password_keeps_trying(tmp_path: Path) -> None:
    server = FakeServer()
    args = collect.parse_args(
        ["--host", "127.0.0.1", "--port", str(server.port), "--out", str(tmp_path)]
    )
    collector = collect.Collector(args, "wrong")

    def backoff() -> None:
        if collector.login_failures >= 12:
            collector.stop = True

    collector.sleep_backoff = backoff
    collector.run()
    events = [json.loads(x)["event"] for x in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert events.count("login_failed") >= 12
    assert "giving_up" not in events


def test_garbage_in_one_reply_does_not_stop_the_rest(tmp_path: Path) -> None:
    server = FakeServer()
    server.log_garbage = True
    server.players_status = 500
    out = tmp_path / "data"
    collector = run_scripted(server, out, [])
    assert server.connections == 1  # из-за мусора не переподключались
    records = list(summarize.read_records(str(out)))
    assert any(r["a"] == "session" for r in records)
    assert any(r["a"] == "players" and r["s"] == 500 for r in records)
    assert collector.counts["GetServerInformation session"] > 5
    garbage = [r for r in records if r["c"] == "GetAdminLog" and r["b"] == "not json {"]
    assert garbage  # непонятный ответ сохранён как есть


def test_broken_surrogate_in_player_name(tmp_path: Path) -> None:
    server = FakeServer()
    server.player_name = "bad\ud83d"  # половинка эмодзи
    out = tmp_path / "data"
    run_scripted(server, out, [])
    assert server.connections == 1
    players = [r for r in summarize.read_records(str(out)) if r["a"] == "players"]
    assert len(players) > 5
    assert players[0]["b"]["players"][0]["name"].startswith("bad")


def test_disk_errors_do_not_look_like_connection_loss(tmp_path: Path) -> None:
    server = FakeServer()
    out = tmp_path / "data"
    args = collect.parse_args(
        [
            "--host",
            "127.0.0.1",
            "--port",
            str(server.port),
            "--out",
            str(out),
            "--session-every",
            "0.1",
            "--players-every",
            "0.1",
        ]
    )
    collector = collect.Collector(args, PASSWORD)
    real_write = collector.raw.write
    broken = {"on": False}

    def write(record: dict[str, Any], now: float | None = None) -> None:
        if broken["on"]:
            raise OSError(28, "No space left on device")
        real_write(record, now)

    collector.raw.write = write
    thread = threading.Thread(target=collector.run)
    thread.start()
    time.sleep(1.2)
    broken["on"] = True
    time.sleep(1.2)
    broken["on"] = False
    before = collector.counts["GetServerInformation session"]
    time.sleep(1.2)
    collector.stop = True
    thread.join(timeout=15)
    assert server.connections == 1
    assert collector.write_errors > 0
    assert collector.counts["GetServerInformation session"] > before


def test_stalled_reply_triggers_reconnect(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(collect, "RESPONSE_TIMEOUT", 1.0)
    server = FakeServer()
    server.stall_next_log = True
    out = tmp_path / "data"
    run_scripted(server, out, [lambda: None, lambda: None])
    assert server.connections >= 2
    events = [json.loads(x)["event"] for x in (out / "events.jsonl").read_text().splitlines()]
    assert "connection_error" in events
    assert events.count("connected") >= 2


def test_log_and_session_report_one_restart_once(tmp_path: Path) -> None:
    server = FakeServer()
    out = tmp_path / "data"

    def change_and_log() -> None:
        server.session = {**server.session, "mapId": "tobruk_warfare", "gameMode": "Warfare"}
        server.log = [*server.log, {"timestamp": "t9", "message": "MATCH START TOBRUK Warfare"}]

    run_scripted(server, out, [change_and_log])
    assert [e["map"] for e in match_events(out)] == ["foy_conquest_day", "tobruk_warfare"]


def test_mode_names_are_normalised() -> None:
    assert summarize.mode_of({"gameMode": "USSR Offensive"}) == "offensive"
    assert summarize.mode_of({"gameMode": "Conquest"}) == "conquest"


def test_summary_reports_mode_coverage(tmp_path: Path) -> None:
    writer = collect.HourlyWriter(str(tmp_path))
    now = time.time()
    for i in range(700):
        writer.write(
            {
                "t": now + i,
                "c": "GetServerInformation",
                "a": "session",
                "b": {
                    "mapId": "kharkov_warfare",
                    "gameMode": "Warfare",
                    "alliedScore": 2,
                    "axisScore": 2,
                    "remainingMatchTime": 5400 - i,
                },
            },
            now + i,
        )
        writer.write(
            {
                "t": now + i,
                "c": "GetServerInformation",
                "a": "players",
                "b": {"players": [{"worldPosition": {"x": 1, "y": 1, "z": 1}}] * 30},
            },
            now + i,
        )
    writer.close()
    matches = summarize.split_matches(summarize.read_records(str(tmp_path)))
    assert len(matches) == 1
    text = "\n".join(summarize.verdict(matches))
    assert "warfare    ЕСТЬ" in text  # noqa: RUF001
    assert "conquest   НЕТ" in text  # noqa: RUF001
