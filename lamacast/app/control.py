"""What the app window asks of the core: saved connections, the server watched, recordings.

The window talks over the WebSocket `/control`: it sends `{"id", "op", ...}`, gets back
`{"type": "reply", "id", "result" | "error"}`, and hears `{"type": "status", ...}` on every
change. Passwords and tokens go in and never come back out, except sealed in an export.
"""

import asyncio
import contextlib
import dataclasses
import json
import logging
import os
import sys
import time
import webbrowser
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from websockets.asyncio.server import ServerConnection

from lamacast.connections import (
    Connection,
    ConnectionsError,
    ConnectionStore,
    ExpiredError,
    Kind,
    TransferError,
    export_connection,
    import_connection,
)
from lamacast.recording import RecordingWriter
from lamacast.service import (
    BackgroundRecorder,
    LivePacing,
    ObservationSession,
    StreamHub,
)
from lamacast.service.match import match_is_over
from lamacast.sources import Source, SourceError

log = logging.getLogger(__name__)

MAX_HOURS = 24 * 366


class ControlError(Exception):
    """A request that cannot be done; the message is shown to the person who asked."""


class Recording:
    """Writes a running session to a file from now on, until stopped or the match is over."""

    def __init__(self, session: ObservationSession, path: Path) -> None:
        self.path = path
        self.started = int(time.time() * 1000)
        self._session = session
        self._updates = session.subscribe()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._recorder = BackgroundRecorder(RecordingWriter(path))
        self._recorder.start()
        self.done = asyncio.create_task(self._write())

    def stop(self) -> None:
        self._session.unsubscribe(self._updates)

    async def _write(self) -> None:
        reason = "stopped"
        first = None
        try:
            async for update in self._updates:
                first = first or update.frame.session.map_name
                if update.frame.session.map_name != first:
                    reason = "match"  # the next match belongs in a file of its own
                    break
                await self._recorder.submit(update.frame, list(update.events))
                if match_is_over(update, first):
                    reason = "match"
                    break
            else:
                reason = self._session.reason or "stopped"
        finally:
            self._session.unsubscribe(self._updates)
            await self._recorder.close(reason)


class Live:
    """One server watched: its session, the hub that streams it, and an optional recording."""

    def __init__(
        self, name: str, connection_id: str | None, session: ObservationSession, number: int
    ) -> None:
        self.name = name
        self.connection_id = connection_id
        self.number = number
        self.session = session
        self.hub = StreamHub(session)
        self.recording: Recording | None = None
        self._runner = asyncio.create_task(session.run())
        self._relay = asyncio.create_task(self.hub.run())

    @property
    def ended(self) -> bool:
        return self._runner.done()

    def stop_at(self, until: int) -> None:
        loop = asyncio.get_running_loop()
        timer = loop.call_later(until / 1000 - time.time(), self.session.stop)
        self._runner.add_done_callback(lambda _: timer.cancel())

    async def wait(self) -> None:
        with contextlib.suppress(Exception):  # the session logs its own failures
            await self._runner
        await self._relay
        if self.recording:
            await self.recording.done

    def status(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "connection": self.connection_id,
            "session": self.number,
            "state": "ended" if self.ended else "live",
            "reason": self.session.reason,
        }


class Control:
    """Serves the requests of the window; one server is watched at a time."""

    def __init__(
        self,
        store: ConnectionStore,
        recordings: Path,
        show_hub: Callable[[StreamHub | None], None],
    ) -> None:
        self._store = store
        self._recordings = recordings
        self._show_hub = show_hub
        self._live: Live | None = None
        self._connecting: str | None = None
        self._number = 0
        self._lock = asyncio.Lock()
        self._listeners: set[asyncio.Queue[str]] = set()
        self._watchers: set[asyncio.Task[None]] = set()

    @property
    def recording(self) -> bool:
        return bool(self._live and self._live.recording and not self._live.recording.done.done())

    # connections

    async def connections(self) -> list[dict[str, Any]]:
        return [public(c) for c in await self._load()]

    async def save(self, fields: dict[str, Any]) -> dict[str, Any]:
        connections = await self._load()
        old = next((c for c in connections if c.id == fields.get("id")), None)
        if old and old.imported:
            raise ControlError("an imported connection cannot be changed")
        connection = parse_connection(fields, old)
        await self._write([*(c for c in connections if c.id != connection.id), connection])
        return public(connection)

    async def delete(self, connection_id: str) -> None:
        await self._write([c for c in await self._load() if c.id != connection_id])

    async def export(self, connection_id: str, password: str, hours: int | None) -> str:
        connection = await self._find(connection_id)
        try:
            return await asyncio.to_thread(export_connection, connection, password, hours)
        except TransferError as error:
            raise ControlError(str(error)) from None

    async def import_(self, text: str, password: str) -> dict[str, Any]:
        try:
            connection = await asyncio.to_thread(import_connection, text, password)
        except (TransferError, ExpiredError) as error:
            raise ControlError(str(error)) from None
        check_connection(connection)
        await self._write([*await self._load(), connection])
        return public(connection)

    async def _find(self, connection_id: str) -> Connection:
        for connection in await self._load():
            if connection.id == connection_id:
                return connection
        raise ControlError("there is no such connection")

    async def _load(self) -> list[Connection]:
        try:
            return await asyncio.to_thread(self._store.load)
        except ConnectionsError as error:
            raise ControlError(str(error)) from None

    async def _write(self, connections: list[Connection]) -> None:
        try:
            await asyncio.to_thread(self._store.save, connections)
        except ConnectionsError as error:
            raise ControlError(str(error)) from None

    # watching

    async def connect(self, connection_id: str) -> None:
        connection = await self._find(connection_id)
        interval = 2.0 if connection.kind is Kind.CRCON else 1.0
        try:
            source = connection.source()
        except ExpiredError as error:
            raise ControlError(str(error)) from None
        await self.watch(connection.name, source, interval, connection.id, connection.expires)

    async def watch(
        self,
        name: str,
        source: AbstractAsyncContextManager[Source],
        interval: float = 1.0,
        connection_id: str | None = None,
        until: int | None = None,
    ) -> None:
        """Stop watching the server before, connect to this one and stream it.

        `until` is when a shared connection expires; watching ends then too.
        """
        async with self._lock:
            await self._stop_watching()
            self._connecting = name
            self._changed()
            try:
                opened = await source.__aenter__()
            except (SourceError, OSError) as error:
                self._connecting = None
                self._changed()
                raise ControlError(str(error)) from None
            self._connecting = None
            self._number += 1
            session = ObservationSession(opened, pacing=LivePacing(interval))
            self._live = Live(name, connection_id, session, self._number)
            self._show_hub(self._live.hub)
            if until is not None:
                self._live.stop_at(until)
            self._follow(self._live, source)
            self._changed()

    async def disconnect(self) -> None:
        async with self._lock:
            await self._stop_watching()
            self._changed()

    async def _stop_watching(self) -> None:
        live, self._live = self._live, None
        if live:
            live.session.stop()
            await live.wait()
            self._show_hub(None)

    def _follow(self, live: Live, source: AbstractAsyncContextManager[Source]) -> None:
        """Close the source once the session is over, whoever ended it."""

        async def follow() -> None:
            try:
                await live.wait()
            finally:
                await source.__aexit__(None, None, None)
                self._changed()

        task = asyncio.create_task(follow())
        self._watchers.add(task)
        task.add_done_callback(self._watchers.discard)

    # recording

    async def record(self) -> dict[str, Any]:
        live = self._live
        if live is None or live.ended:
            raise ControlError("nothing is being watched")
        if self.recording:
            raise ControlError("already recording")
        path = self._recordings / f"match_{datetime.now():%Y%m%d_%H%M%S}.lcast"
        live.recording = Recording(live.session, path)
        live.recording.done.add_done_callback(lambda _: self._changed())
        self._changed()
        return {"name": path.name}

    async def stop_recording(self) -> None:
        if self._live and self._live.recording:
            self._live.recording.stop()
            await self._live.recording.done

    def recordings(self) -> list[dict[str, Any]]:
        files = sorted(
            self._recordings.glob("*.lcast"), key=lambda f: f.stat().st_mtime, reverse=True
        )
        return [
            {
                "name": f.name,
                "size": f.stat().st_size,
                "modified": int(f.stat().st_mtime * 1000),
            }
            for f in files
        ]

    async def open_recordings(self) -> None:
        try:
            await asyncio.to_thread(open_folder, self._recordings)
        except OSError as error:
            raise ControlError(str(error)) from None

    # status

    def status(self) -> dict[str, Any]:
        live = self._live.status() if self._live else None
        if self._connecting:
            live = {"name": self._connecting, "state": "connecting"}
        recording = None
        if self.recording and self._live and self._live.recording:
            recording = {
                "name": self._live.recording.path.name,
                "started": self._live.recording.started,
            }
        return {"type": "status", "live": live, "recording": recording}

    def _changed(self) -> None:
        message = json.dumps(self.status())
        for listener in self._listeners:
            listener.put_nowait(message)

    async def close(self) -> None:
        """Finish the recording and let go of the server."""
        await self.disconnect()
        if self._watchers:
            await asyncio.wait(self._watchers)

    # the socket

    async def serve(self, connection: ServerConnection) -> None:
        """The `/control` socket of one window."""
        queue: asyncio.Queue[str] = asyncio.Queue()
        self._listeners.add(queue)
        sender = asyncio.create_task(self._send_status(connection, queue))
        try:
            await connection.send(json.dumps(self.status()))
            async for text in connection:
                await connection.send(json.dumps(await self.answer(str(text))))
        finally:
            self._listeners.discard(queue)
            sender.cancel()

    async def _send_status(self, connection: ServerConnection, queue: asyncio.Queue[str]) -> None:
        while True:
            await connection.send(await queue.get())

    async def answer(self, text: str) -> dict[str, Any]:
        try:
            request = json.loads(text)
            ident = request.get("id")
        except (ValueError, AttributeError):
            return {"type": "reply", "id": None, "error": "not a request"}
        try:
            return {"type": "reply", "id": ident, "result": await self._do(request)}
        except ControlError as error:
            return {"type": "reply", "id": ident, "error": str(error)}

    async def _do(self, request: dict[str, Any]) -> Any:
        op = request.get("op")
        if op == "connections":
            return await self.connections()
        if op == "save":
            return await self.save(request.get("connection") or {})
        if op == "delete":
            return await self.delete(str(request.get("connection")))
        if op == "export":
            password, hours = str(request.get("password") or ""), parse_hours(request.get("hours"))
            return await self.export(str(request.get("connection")), password, hours)
        if op == "import":
            text, password = str(request.get("text") or ""), str(request.get("password") or "")
            return await self.import_(text, password)
        if op == "connect":
            return await self.connect(str(request.get("connection")))
        if op == "disconnect":
            return await self.disconnect()
        if op == "record":
            return await self.record()
        if op == "stop_recording":
            return await self.stop_recording()
        if op == "recordings":
            return self.recordings()
        if op == "open_recordings":
            return await self.open_recordings()
        raise ControlError(f"unknown request {op!r}")


def open_folder(folder: Path) -> None:
    """Show the folder in the file manager."""
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(folder)
    else:
        webbrowser.open(folder.as_uri())


def public(connection: Connection) -> dict[str, Any]:
    """What the window may know of a connection: everything but the secret."""
    return {
        "id": connection.id,
        "name": connection.name,
        "kind": connection.kind.value,
        "address": connection.address,
        "imported": connection.imported,
        "expires": connection.expires,
        "expired": connection.expired,
    }


def parse_hours(value: Any) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not 0 < value <= MAX_HOURS:
        raise ControlError("choose how long the connection works")
    return value


def parse_connection(fields: dict[str, Any], old: Connection | None) -> Connection:
    """A connection from the form; a blank secret keeps the one saved before."""
    name = str(fields.get("name") or "").strip()
    address = str(fields.get("address") or "").strip()
    secret = str(fields.get("secret") or "") or (old.secret if old else "")
    try:
        kind = Kind(str(fields.get("kind")))
    except ValueError:
        raise ControlError("choose RCON or CRCON") from None
    connection = Connection(name, kind, address, secret)
    if old:
        connection = dataclasses.replace(connection, id=old.id)
    check_connection(connection)
    return connection


def check_connection(connection: Connection) -> None:
    if not connection.name:
        raise ControlError("the connection needs a name")
    if not connection.secret:
        raise ControlError("the connection needs a password or token")
    address = connection.address
    if connection.kind is Kind.RCON:
        host, _, port = address.rpartition(":")
        if not host or not port.isdigit() or not 0 < int(port) < 65536:
            raise ControlError("an RCON address is host:port")
    elif urlsplit(address).scheme not in ("http", "https") or not urlsplit(address).hostname:
        raise ControlError("a CRCON address starts with http:// or https://")
