"""Долгий сбор сырых ответов RCON v2 (только чтение) для исследования режимов.

Запуск: python collect.py --host 1.2.3.4 --port 27230 --out data
Пароль берётся из переменной HLL_RCON_PASSWORD, из --password-file или спрашивается в консоли.
Только стандартная библиотека, Python 3.8+.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import gzip
import json
import logging
import os
import shutil
import signal
import socket
import struct
import sys
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, Optional, Set, Tuple

MAGIC = 0xDE450508
RESPONSE_TIMEOUT = 20.0
SPLIT_DEBOUNCE = 15.0  # лог и сессия показывают один и тот же рестарт с разницей в секунды

# Команда -> разрешённые аргументы (None — любые). Всё остальное не уйдёт на сервер.
ALLOWED: Dict[str, Optional[Set[str]]] = {
    "GetServerInformation": {"players", "session", "serverconfig", "mapsequence", "maprotation"},
    "GetAdminLog": None,
    "GetClientReferenceData": {"SetSectorLayout", "AddMapToRotation"},
    "GetDisplayableCommands": None,
}
HANDSHAKE_COMMANDS = ("ServerConnect", "Login")

log = logging.getLogger("collector")


class NotAllowedError(Exception):
    """Команда не из белого списка."""


class LoginError(Exception):
    """Сервер отказал во входе: повторять бесполезно."""


def check_allowed(command: str, arg: str) -> None:
    if command in HANDSHAKE_COMMANDS:
        return
    if command not in ALLOWED:
        raise NotAllowedError(command)
    names = ALLOWED[command]
    if names is not None and arg not in names:
        raise NotAllowedError("%s %s" % (command, arg))


def request_body(command: str, arg: str, span: int = 0) -> Any:
    """Тело запроса так, как его ждёт сервер."""
    if command == "GetServerInformation":
        return {"Name": arg, "Value": ""}
    if command == "GetAdminLog":
        return {"LogBackTrackTime": span, "Filters": ""}
    return arg


class RconConnection:
    """Одно TCP-соединение: рукопожатие, вход, запрос-ответ."""

    def __init__(self, host: str, port: int, password: str) -> None:
        self.host = host
        self.port = port
        self._password = password
        self._sock: Optional[socket.socket] = None
        self._key = b""
        self._token = ""
        self._request_id = 0

    def open(self) -> None:
        self._sock = socket.create_connection((self.host, self.port), timeout=RESPONSE_TIMEOUT)
        self._sock.settimeout(RESPONSE_TIMEOUT)
        self._request_id = 0
        reply = self._call("ServerConnect", None)
        if reply.get("statusCode") != 200:
            raise ConnectionError("ServerConnect: %s" % reply.get("statusCode"))
        self._key = base64.b64decode(reply.get("contentBody", ""))
        reply = self._call("Login", self._password)
        if reply.get("statusCode") != 200:
            raise LoginError("Login: %s %s" % (reply.get("statusCode"), reply.get("statusMessage")))
        self._token = reply.get("contentBody", "")

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None
        self._key = b""
        self._token = ""

    def query(self, command: str, arg: str = "", span: int = 0) -> Dict[str, Any]:
        check_allowed(command, arg)
        return self._call(command, request_body(command, arg, span))

    def _call(self, command: str, body: Any) -> Dict[str, Any]:
        self._send(command, body)
        return self._read()

    def _xor(self, data: bytes) -> bytes:
        key = self._key
        if not key:
            return data
        return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))

    def _send(self, command: str, body: Any) -> None:
        if self._sock is None:
            raise ConnectionError("not connected")
        if body is not None and not isinstance(body, str):
            body = json.dumps(body, separators=(",", ":"))
        payload = {"Name": command, "AuthToken": self._token, "ContentBody": body, "Version": 2}
        raw = self._xor(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        self._request_id += 1
        self._sock.sendall(struct.pack("<III", MAGIC, self._request_id, len(raw)) + raw)

    def _read(self) -> Dict[str, Any]:
        magic, response_id, length = struct.unpack("<III", self._read_exact(12))
        if magic != MAGIC:
            raise ConnectionError("bad magic %08X" % magic)
        if response_id != self._request_id:
            log.debug("response id %d, request id %d", response_id, self._request_id)
        text = self._xor(self._read_exact(length)).decode("utf-8", errors="replace")
        return json.loads(text)

    def _read_exact(self, size: int) -> bytes:
        if self._sock is None:
            raise ConnectionError("not connected")
        chunks = []
        left = size
        while left > 0:
            chunk = self._sock.recv(left)
            if not chunk:
                raise ConnectionError("connection closed")
            chunks.append(chunk)
            left -= len(chunk)
        return b"".join(chunks)


def encode_line(record: Dict[str, Any]) -> bytes:
    """Одна JSON-строка. Обрывок суррогатной пары в имени игрока не должен ронять запись."""
    try:
        return (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    except UnicodeEncodeError:
        return (json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")


class HourlyWriter:
    """Пишет JSON-строки в gzip-файлы по часам; после каждой записи данные сброшены на диск."""

    def __init__(self, directory: str, prefix: str = "pre") -> None:
        self.directory = directory
        self.prefix = prefix
        self._name = ""
        self._file: Optional[Any] = None
        os.makedirs(directory, exist_ok=True)

    def write(self, record: Dict[str, Any], now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        name = "%s-%s.jsonl.gz" % (self.prefix, time.strftime("%Y%m%d-%H", time.gmtime(now)))
        if name != self._name:
            self.close()
            self._file = gzip.open(os.path.join(self.directory, name), "ab", 6)
            self._name = name
        assert self._file is not None
        self._file.write(encode_line(record))
        self._file.flush()

    def set_prefix(self, prefix: str) -> None:
        """Следующие записи пойдут в новый файл (например, на новый матч)."""
        self.prefix = prefix

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
        self._file = None
        self._name = ""


def match_prefix(now: float, map_id: Any, mode: Any) -> str:
    label = "".join(c if c.isalnum() or c in "-_" else "_" for c in "%s-%s" % (map_id, mode))
    return "m%s-%s" % (time.strftime("%Y%m%d-%H%M%S", time.gmtime(now)), label)


def parse_body(reply: Dict[str, Any]) -> Any:
    """contentBody приходит строкой с JSON; если не разобрался, остаётся строкой."""
    body = reply.get("contentBody")
    if isinstance(body, str):
        try:
            return json.loads(body)
        except ValueError:
            return body
    return body


def strip_private(command: str, arg: str, body: Any) -> Any:
    """Из списка игроков убираем eosId: он нужен только платформе, исследованию не нужен."""
    if command == "GetServerInformation" and arg == "players" and isinstance(body, dict):
        for player in body.get("players") or []:
            if isinstance(player, dict):
                player.pop("eosId", None)
    return body


class LogDeduper:
    """Окна GetAdminLog перекрываются: отдаём только строки, которых ещё не видели.

    Одинаковые строки в одну секунду считаем по количеству, чтобы не потерять второе убийство.
    """

    def __init__(self, forget_after: float = 600.0) -> None:
        self._emitted: Dict[Tuple[str, str], Tuple[int, float]] = {}
        self._forget_after = forget_after

    def fresh(self, entries: Any, now: Optional[float] = None) -> list:
        now = time.time() if now is None else now
        groups: Dict[Tuple[str, str], list] = {}
        for entry in entries if isinstance(entries, list) else []:
            if isinstance(entry, dict):
                key = (str(entry.get("timestamp")), str(entry.get("message")))
                groups.setdefault(key, []).append(entry)
        out = []
        for key, items in groups.items():
            known = self._emitted.get(key, (0, now))[0]
            out.extend(items[known:])
            self._emitted[key] = (max(known, len(items)), now)
        for key in [k for k, (_, seen) in self._emitted.items() if now - seen > self._forget_after]:
            del self._emitted[key]
        return out


class Collector:
    def __init__(self, args: argparse.Namespace, password: str) -> None:
        self.args = args
        self.password = password
        self.conn: Optional[RconConnection] = None
        self.raw = HourlyWriter(args.out)
        self.events = open(os.path.join(args.out, "events.jsonl"), "a", encoding="utf-8")
        self.dedupe = LogDeduper()
        self.stop = False
        self.failures = 0
        self.login_failures = 0
        self.match_key: Optional[Tuple[Any, ...]] = None
        self.last_remaining: Optional[float] = None
        self.last_scores: Optional[Tuple[Any, Any]] = None
        self.pending_split = ""
        self.last_log_ok = 0.0
        self.modes_seen: Dict[str, int] = {}
        self.counts: Dict[str, int] = {}
        self.last_ok = 0.0
        self.disk_low = False
        self.due: Dict[str, float] = {}
        self.write_errors = 0
        self.job_errors: Dict[str, int] = {}
        self.job_error_logged: Dict[str, float] = {}
        self.last_split = 0.0

    def event(self, kind: str, **data: Any) -> None:
        record = {"t": time.time(), "event": kind}
        record.update(data)
        try:
            self.events.write(encode_line(record).decode("utf-8"))
            self.events.flush()
        except OSError as exc:
            log.error("events.jsonl: %s", exc)
        log.info("%s %s", kind, data if data else "")

    def run(self) -> None:
        self.event("start", host=self.args.host, port=self.args.port, version=1)
        while not self.stop:
            try:
                self.connect()
                self.poll_loop()
            except LoginError as exc:
                self.login_failures += 1
                self.event("login_failed", error=str(exc), count=self.login_failures)
                self.sleep_backoff()
            except NotAllowedError:
                raise
            except Exception as exc:  # noqa: BLE001 - сборщик не должен падать до конца матча
                self.failures += 1
                self.event("connection_error", error=str(exc), count=self.failures)
                self.sleep_backoff()
            finally:
                self.disconnect()
        self.event("stop", counts=self.counts)
        self.raw.close()
        self.events.close()

    def connect(self) -> None:
        self.conn = RconConnection(self.args.host, self.args.port, self.password)
        self.conn.open()
        self.login_failures = 0
        self.event("connected", after_failures=self.failures)
        self.failures = 0
        self.due = {}

    def disconnect(self) -> None:
        if self.conn is not None:
            self.conn.close()
        self.conn = None

    def sleep_backoff(self) -> None:
        delay = min(60, 2 ** min(self.failures + self.login_failures, 6))
        end = time.time() + delay
        while not self.stop and time.time() < end:
            time.sleep(0.5)

    def poll_loop(self) -> None:
        a = self.args
        jobs: Tuple[Tuple[str, float, Callable[[], None]], ...] = (
            ("session", a.session_every, lambda: self.fetch("GetServerInformation", "session")),
            ("players", a.players_every, lambda: self.fetch("GetServerInformation", "players")),
            ("log", a.log_every, self.fetch_log),
            ("static", a.static_every, self.fetch_static),
            ("once", 1e12, self.fetch_once),
        )
        while not self.stop:
            now = time.time()
            for name, every, job in jobs:
                if now >= self.due.get(name, 0.0):
                    self.due[name] = now + every
                    self.run_job(name, job)
            self.run_job("heartbeat", lambda: self.heartbeat(now))
            time.sleep(0.05)

    def run_job(self, name: str, job: Callable[[], None]) -> None:
        """Сбой одного запроса (мусор в ответе, ошибка записи) не должен останавливать остальные."""
        try:
            job()
        except (OSError, LoginError, NotAllowedError):
            raise
        except Exception as exc:  # noqa: BLE001
            self.job_error(name, exc)

    def write_raw(self, record: Dict[str, Any], now: float) -> None:
        """Ошибка диска не должна выглядеть как обрыв связи: пишем дальше, когда место появится."""
        try:
            self.raw.write(record, now)
        except OSError as exc:
            self.raw.close()
            self.write_errors += 1
            self.job_error("write", exc)

    def job_error(self, name: str, exc: BaseException) -> None:
        self.job_errors[name] = self.job_errors.get(name, 0) + 1
        now = time.time()
        if now - self.job_error_logged.get(name, 0.0) >= 60:
            self.job_error_logged[name] = now
            self.event("job_error", job=name, error="%s: %s" % (type(exc).__name__, exc),
                       count=self.job_errors[name])

    def fetch(self, command: str, arg: str = "", span: int = 0) -> Any:
        assert self.conn is not None
        started = time.time()
        reply = self.conn.query(command, arg, span)
        key = "%s %s" % (command, arg)
        self.counts[key] = self.counts.get(key, 0) + 1
        self.last_ok = time.time()
        body = strip_private(command, arg, parse_body(reply))
        if command == "GetServerInformation" and arg == "session":
            self.watch_session(body)  # до записи: первый кадр нового матча идёт в новый файл
        if command == "GetServerInformation" and arg == "players" and self.disk_low:
            return body
        self.write_raw({"t": started, "c": command, "a": arg, "s": reply.get("statusCode"),
                        "ms": round((time.time() - started) * 1000), "b": body}, started)
        return body

    def fetch_log(self) -> None:
        assert self.conn is not None
        started = time.time()
        span = self.args.log_window
        if self.last_log_ok:  # после обрыва связи добираем всё, что пропустили
            span = max(span, min(3600, int(started - self.last_log_ok) + 15))
        else:
            span = max(span, self.args.log_first_window)
        reply = self.conn.query("GetAdminLog", "", span)
        self.counts["GetAdminLog"] = self.counts.get("GetAdminLog", 0) + 1
        self.last_ok = self.last_log_ok = time.time()
        body = parse_body(reply)
        entries = body.get("entries") if isinstance(body, dict) else None
        status = reply.get("statusCode")
        if not entries:
            if entries is None:  # ошибка сервера или непонятный ответ: сохраняем как есть
                self.write_raw({"t": started, "c": "GetAdminLog", "a": "", "s": status, "b": body},
                               started)
            return
        # Окно целиком, без отбора: страховка на случай, если отбор повторов ошибётся.
        self.write_raw({"t": started, "c": "GetAdminLog", "a": "window", "s": status,
                        "span": span, "b": entries}, started)
        fresh = self.dedupe.fresh(entries, started)
        self.watch_log(fresh)
        if fresh:
            self.write_raw({"t": started, "c": "GetAdminLogNew", "a": "", "s": status,
                            "b": fresh}, started)

    def watch_log(self, entries: list) -> None:
        """Рестарт из RCON-панели или смена карты оставляют в логе строку MATCH START."""
        for entry in entries:
            if str(entry.get("message", "")).upper().startswith("MATCH START"):
                if time.time() - self.last_split > SPLIT_DEBOUNCE:
                    self.pending_split = "log: " + str(entry.get("message"))[:80]
                self.due["session"] = 0.0

    def fetch_static(self) -> None:
        for command, arg in (("GetClientReferenceData", "SetSectorLayout"),
                             ("GetServerInformation", "serverconfig"),
                             ("GetServerInformation", "mapsequence"),
                             ("GetServerInformation", "maprotation")):
            self.fetch(command, arg)

    def fetch_once(self) -> None:
        for command, arg in (("GetClientReferenceData", "AddMapToRotation"),
                             ("GetDisplayableCommands", "")):
            try:
                self.fetch(command, arg)
            except (OSError, ConnectionError):
                raise
            except ValueError as exc:
                self.event("probe_failed", command=command, error=str(exc))

    def watch_session(self, body: Any) -> None:
        """Новая карта, режим или рестарт матча: новый файл и свежая раскладка с настройками."""
        if not isinstance(body, dict):
            return
        key = (body.get("mapId") or body.get("mapName"), body.get("gameMode"))
        restart = self.restart_reason(body)
        reason = self.pending_split
        if key != self.match_key:
            reason = reason or "map or mode changed"
        elif time.time() - self.last_split > SPLIT_DEBOUNCE:
            reason = reason or restart
        if not reason:
            return
        self.pending_split = ""
        self.last_split = time.time()
        self.match_key = key
        mode = str(body.get("gameMode"))
        self.modes_seen[mode] = self.modes_seen.get(mode, 0) + 1
        self.raw.set_prefix(match_prefix(time.time(), key[0], mode))
        self.event("match", map=key[0], mode=mode, reason=reason, players=body.get("playerCount"),
                   remaining=body.get("remainingMatchTime"), scores=self.last_scores)
        self.due["static"] = 0.0

    def restart_reason(self, body: Dict[str, Any]) -> str:
        """Признаки рестарта без смены карты: время пошло заново или счёт сбросился."""
        reason = ""
        remaining = body.get("remainingMatchTime")
        scores = (body.get("alliedScore"), body.get("axisScore"))
        if isinstance(remaining, (int, float)):
            jump = self.last_remaining is not None and remaining > self.last_remaining + 120
            if jump and "offensive" not in str(body.get("gameMode")).lower():
                reason = "remaining time jumped up"
            elif jump:
                self.event("phase_or_restart", remaining=remaining, was=self.last_remaining)
            self.last_remaining = remaining
        old = self.last_scores
        if all(isinstance(x, int) for x in scores) and old and all(isinstance(x, int) for x in old):
            if sum(scores) < sum(old) and str(body.get("gameMode")).lower() == "warfare":
                reason = reason or "score reset"
        self.last_scores = scores
        return reason

    def heartbeat(self, now: float) -> None:
        if now < self.due.get("beat", 0.0):
            return
        self.due["beat"] = now + 30
        free_mb = shutil.disk_usage(self.args.out).free // (1024 * 1024)
        low = free_mb < self.args.min_free_mb
        if low != self.disk_low:
            self.event("disk_low" if low else "disk_ok", free_mb=free_mb)
        self.disk_low = low
        status = {"updated": now, "last_ok": self.last_ok, "free_mb": free_mb,
                  "modes_seen": self.modes_seen, "counts": self.counts,
                  "job_errors": self.job_errors, "write_errors": self.write_errors,
                  "match": list(self.match_key) if self.match_key else None}
        tmp = os.path.join(self.args.out, "status.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(status, f)
        os.replace(tmp, os.path.join(self.args.out, "status.json"))


def read_password(args: argparse.Namespace) -> str:
    if args.password_file:
        with open(args.password_file, encoding="utf-8") as f:
            return f.read().strip()
    env = os.environ.get("HLL_RCON_PASSWORD")
    if env:
        return env
    if sys.stdin.isatty():
        return getpass.getpass("RCON password: ")
    raise SystemExit("Нужен пароль: HLL_RCON_PASSWORD, --password-file или запуск в консоли")


def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--host", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", default="data", help="папка для записей (создастся)")
    p.add_argument("--password-file")
    p.add_argument("--session-every", type=float, default=1.0)
    p.add_argument("--players-every", type=float, default=1.0)
    p.add_argument("--log-every", type=float, default=3.0)
    p.add_argument("--log-window", type=int, default=30, help="глубина GetAdminLog, секунд")
    p.add_argument("--log-first-window", type=int, default=900,
                   help="глубина первого запроса лога после запуска, секунд")
    p.add_argument("--static-every", type=float, default=600.0)
    p.add_argument("--min-free-mb", type=int, default=1000,
                   help="при меньшем месте игроков писать перестаём")
    return p.parse_args(argv)


def main(argv: Optional[list] = None) -> int:
    args = parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(os.path.join(args.out, "collector.log"), encoding="utf-8")],
    )
    collector = Collector(args, read_password(args))

    def on_signal(signum: int, frame: Any) -> None:
        collector.stop = True

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    collector.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
