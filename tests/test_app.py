import argparse
import asyncio
import json
import logging
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.client import ClientConnection, connect

from lamacast.app import main as app
from lamacast.app.control import Control, ControlError, Recording, parse_connection
from lamacast.app.core import Core
from lamacast.cli import PASSWORD_VARIABLE
from lamacast.connections import Connection, ConnectionStore, Kind, export_connection
from lamacast.recording import RecordingReader
from lamacast.service.files import StaticFiles
from lamacast.sources import RconSource
from tests.fake_rcon import FakeRconServer
from tests.test_connections import MemoryKeychain
from tests.test_stream import Stream, frame_on, until


@pytest.fixture
def files(tmp_path: Path) -> StaticFiles:
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<html>app</html>", "utf-8")
    return StaticFiles({"/": ui})


@pytest.fixture
def store(tmp_path: Path) -> ConnectionStore:
    return ConnectionStore(tmp_path / "connections.json", keychain=MemoryKeychain())


@pytest.fixture
def core(files: StaticFiles, store: ConnectionStore, tmp_path: Path) -> Iterator[Core]:
    core = Core(files, store, tmp_path / "recordings", port=0)
    core.start()
    yield core
    core.stop()


def get(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


def socket_url(core: Core, path: str) -> str:
    return f"{core.page.replace('http://', 'ws://')}{path}?token={core.token}"


def first_message(url: str) -> str:
    async def go() -> str:
        async with connect(url) as client:
            return str(await client.recv())

    return asyncio.run(go())


class Window:
    """The control socket as the UI uses it: requests, their replies and the statuses heard."""

    def __init__(self, client: ClientConnection) -> None:
        self._client = client
        self._next = 0
        self.statuses: list[dict[str, Any]] = []

    async def ask(self, op: str, **fields: Any) -> dict[str, Any]:
        self._next += 1
        await self._client.send(json.dumps({"id": self._next, "op": op, **fields}))
        while True:
            message = json.loads(await self._client.recv())
            if message["type"] == "status":
                self.statuses.append(message)
            elif message["id"] == self._next:
                return dict(message)

    async def status(self, check: Any) -> dict[str, Any]:
        """Wait for a status that passes `check`."""
        async with asyncio.timeout(10):
            while True:
                if self.statuses and check(self.statuses[-1]):
                    return self.statuses[-1]
                self.statuses.append(json.loads(await self._client.recv()))


def drive(core: Core, script: Any) -> Any:
    async def go() -> Any:
        async with connect(socket_url(core, "control")) as client:
            window = Window(client)
            window.statuses.append(json.loads(await client.recv()))
            return await script(window)

    return asyncio.run(go())


# the core


def test_the_core_serves_the_ui_until_stopped(
    files: StaticFiles, store: ConnectionStore, tmp_path: Path
) -> None:
    core = Core(files, store, tmp_path / "recordings", port=0)
    page = core.start()
    try:
        assert page.startswith("http://127.0.0.1:")
        assert get(page) == (200, b"<html>app</html>")
        assert get(page + "stream")[0] == 404
    finally:
        core.stop()
    assert not core._thread.is_alive()
    with pytest.raises(urllib.error.URLError):
        get(page)


def test_a_taken_port_gives_way_to_another(
    files: StaticFiles, store: ConnectionStore, tmp_path: Path
) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        core = Core(files, store, tmp_path / "recordings", port=port)
        page = core.start()
        try:
            assert f":{port}/" not in page
            assert get(page)[0] == 200
        finally:
            core.stop()


def watching(fake_rcon: FakeRconServer, record: bool = True) -> Any:
    async def opening(control: Control) -> None:
        source = RconSource(fake_rcon.host, fake_rcon.port, fake_rcon.password)
        await control.watch("Fake", source, interval=0.05)
        if record:
            await control.record()

    return opening


def test_closing_finishes_the_recording(
    files: StaticFiles, store: ConnectionStore, fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    core = Core(files, store, tmp_path / "recordings", port=0)
    core.start(watching(fake_rcon))
    try:
        assert core.recording
        time.sleep(0.5)
    finally:
        core.stop()
    assert not core.recording
    [path] = (tmp_path / "recordings").glob("*.lcast")
    reader = RecordingReader(path)
    assert reader.complete
    assert reader.header["map"] == "foy_warfare"
    assert len(list(reader.frames())) > 3


def test_the_stream_needs_the_token_of_this_start(
    files: StaticFiles, store: ConnectionStore, fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    core = Core(files, store, tmp_path / "recordings", port=0)
    page = core.start(watching(fake_rcon, record=False))
    try:
        assert not core.recording
        assert '"hello"' in first_message(socket_url(core, "stream"))
        assert get(f"{page}stream")[0] == 401
    finally:
        core.stop()


def test_a_rejected_password_stops_the_start(
    files: StaticFiles, store: ConnectionStore, fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    async def opening(control: Control) -> None:
        await control.watch("Fake", RconSource(fake_rcon.host, fake_rcon.port, "wrong"))

    core = Core(files, store, tmp_path / "recordings", port=0)
    with pytest.raises(ControlError, match="password"):
        core.start(opening)
    core.stop()
    assert not core._thread.is_alive()


def test_recordings_are_given_only_with_the_token(core: Core, tmp_path: Path) -> None:
    (tmp_path / "recordings" / "m.lcast").write_bytes(b"lcast")
    assert get(f"{core.page}recordings/m.lcast?token={core.token}") == (200, b"lcast")
    assert get(f"{core.page}recordings/m.lcast")[0] == 401
    assert get(f"{core.page}recordings/other.lcast?token={core.token}")[0] == 404


def test_the_control_socket_needs_the_token(core: Core) -> None:
    assert get(f"{core.page}control")[0] == 401
    assert '"status"' in first_message(socket_url(core, "control"))


# the control socket


def test_the_admin_connects_watches_records_and_finds_the_recording(
    core: Core, fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    async def script(window: Window) -> dict[str, Any]:
        fields = {
            "name": "Fake",
            "kind": "rcon",
            "address": f"{fake_rcon.host}:{fake_rcon.port}",
            "secret": fake_rcon.password,
        }
        saved = (await window.ask("save", connection=fields))["result"]
        listed = (await window.ask("connections"))["result"]
        assert listed == [saved]
        assert "secret" not in saved
        assert (await window.ask("connect", connection=saved["id"])) == {
            "type": "reply",
            "id": 3,
            "result": None,
        }
        live = await window.status(lambda s: (s["live"] or {}).get("state") == "live")
        assert live["live"]["name"] == "Fake"
        assert '"hello"' in await stream_hello(core)
        name = (await window.ask("record"))["result"]["name"]
        await window.status(lambda s: s["recording"] and s["recording"]["name"] == name)
        await asyncio.sleep(2.2)  # saved connections are polled once a second
        await window.ask("stop_recording")
        await window.status(lambda s: s["recording"] is None)
        recordings = (await window.ask("recordings"))["result"]
        await window.ask("disconnect")
        await window.status(lambda s: s["live"] is None)
        return {"name": name, "recordings": recordings}

    result = drive(core, script)
    assert [r["name"] for r in result["recordings"]] == [result["name"]]
    reader = RecordingReader(tmp_path / "recordings" / result["name"])
    assert reader.complete
    assert len(list(reader.frames())) >= 2
    assert fake_rcon.password.encode() not in (tmp_path / "connections.json").read_bytes()


async def stream_hello(core: Core) -> str:
    async with connect(socket_url(core, "stream")) as client:
        return str(await client.recv())


def test_a_failed_connection_is_answered_not_kept(core: Core, fake_rcon: FakeRconServer) -> None:
    async def script(window: Window) -> dict[str, Any]:
        fields = {
            "name": "Fake",
            "kind": "rcon",
            "address": f"{fake_rcon.host}:{fake_rcon.port}",
            "secret": "wrong",
        }
        saved = (await window.ask("save", connection=fields))["result"]
        reply = await window.ask("connect", connection=saved["id"])
        status = await window.status(lambda s: s["live"] is None)
        return {"reply": reply, "status": status}

    result = drive(core, script)
    assert "password" in result["reply"]["error"]
    assert "wrong" not in result["reply"]["error"]


def test_bad_requests_get_an_error(core: Core) -> None:
    async def script(window: Window) -> list[dict[str, Any]]:
        return [
            await window.ask("record"),
            await window.ask("launch"),
            await window.ask("connect", connection="nope"),
            await window.ask("save", connection={"name": "x", "kind": "rcon"}),
        ]

    replies = drive(core, script)
    assert all("error" in reply for reply in replies)


def test_the_core_decides_which_folder_to_open(
    core: Core, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[Path] = []
    monkeypatch.setattr("lamacast.app.control.open_folder", opened.append)

    async def script(window: Window) -> dict[str, Any]:
        return await window.ask("open_recordings", path="C:/Windows")

    assert "error" not in drive(core, script)
    assert opened == [tmp_path / "recordings"]


def test_a_folder_that_does_not_open_is_explained(
    core: Core, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(folder: Path) -> None:
        raise OSError("no file manager")

    monkeypatch.setattr("lamacast.app.control.open_folder", refuse)

    async def script(window: Window) -> dict[str, Any]:
        return await window.ask("open_recordings")

    assert drive(core, script)["error"] == "no file manager"


def test_a_blank_secret_keeps_the_saved_one() -> None:
    old = Connection("Main", Kind.RCON, "10.0.0.5:7779", "pw")
    edited = parse_connection(
        {"id": old.id, "name": "Renamed", "kind": "rcon", "address": "10.0.0.6:7779"}, old
    )
    assert (edited.id, edited.name, edited.secret) == (old.id, "Renamed", "pw")


@pytest.mark.parametrize(
    "fields",
    [
        {"name": "", "kind": "rcon", "address": "h:1", "secret": "s"},
        {"name": "n", "kind": "telnet", "address": "h:1", "secret": "s"},
        {"name": "n", "kind": "rcon", "address": "h", "secret": "s"},
        {"name": "n", "kind": "rcon", "address": "h:70000", "secret": "s"},
        {"name": "n", "kind": "crcon", "address": "crcon.example", "secret": "s"},
        {"name": "n", "kind": "rcon", "address": "h:1", "secret": ""},
    ],
)
def test_a_connection_must_make_sense(fields: dict[str, str]) -> None:
    with pytest.raises(ControlError):
        parse_connection(fields, None)


# export and import


def test_a_connection_is_handed_over_without_showing_its_secret(
    core: Core,
    store: ConnectionStore,
    fake_rcon: FakeRconServer,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.WARNING, "websockets")  # as the app does
    address = f"{fake_rcon.host}:{fake_rcon.port}"
    own = Connection("Fake", Kind.RCON, address, fake_rcon.password)
    store.save([own])

    async def script(window: Window) -> list[dict[str, Any]]:
        exported = await window.ask("export", connection=own.id, password="correct horse", hours=1)
        text = exported["result"]
        wrong = await window.ask("import", text=text, password="wrong horse")
        assert "wrong password" in wrong["error"]
        imported = await window.ask("import", text=text, password="correct horse")
        ident = imported["result"]["id"]
        again = await window.ask("export", connection=ident, password="correct horse")
        assert "cannot be exported" in again["error"]
        fields = {"id": ident, "name": "x", "kind": "rcon", "address": "evil:1"}
        changed = await window.ask("save", connection=fields)
        assert "cannot be changed" in changed["error"]
        connected = await window.ask("connect", connection=ident)
        assert connected["result"] is None
        listed = await window.ask("connections")
        return [exported, wrong, imported, again, changed, connected, listed, *window.statuses]

    said = drive(core, script)
    [mine, theirs] = said[6]["result"]
    assert (mine["imported"], mine["expires"]) == (False, None)
    assert theirs["imported"]
    assert not theirs["expired"]
    assert theirs["expires"] > time.time() * 1000
    assert mine["id"] != theirs["id"]
    output = capsys.readouterr()
    for place in (json.dumps(said), caplog.text, output.out, output.err):
        assert fake_rcon.password not in place
        assert "correct horse" not in place


def test_an_expired_connection_is_listed_but_does_not_connect(
    core: Core, store: ConnectionStore
) -> None:
    old = Connection("Old", Kind.RCON, "10.0.0.5:7779", "pw", imported=True, expires=1000)
    store.save([old])

    async def script(window: Window) -> None:
        [listed] = (await window.ask("connections"))["result"]
        assert listed["expired"]
        assert "expired" in (await window.ask("connect", connection=old.id))["error"]

    drive(core, script)


def test_watching_ends_when_the_connection_expires(
    core: Core, store: ConnectionStore, fake_rcon: FakeRconServer
) -> None:
    address = f"{fake_rcon.host}:{fake_rcon.port}"
    until = int(time.time() * 1000) + 3000
    lent = Connection("Lent", Kind.RCON, address, fake_rcon.password, imported=True, expires=until)
    store.save([lent])

    async def script(window: Window) -> None:
        assert (await window.ask("connect", connection=lent.id))["result"] is None
        await window.status(lambda s: (s["live"] or {}).get("state") == "ended")

    drive(core, script)
    assert time.time() * 1000 >= until - 50


@pytest.mark.parametrize("hours", [0, -1, 1.5, "24", True, 10**6])
def test_a_strange_lifetime_is_refused(core: Core, store: ConnectionStore, hours: Any) -> None:
    own = Connection("Main", Kind.RCON, "10.0.0.5:7779", "pw")
    store.save([own])

    async def script(window: Window) -> dict[str, Any]:
        return await window.ask("export", connection=own.id, password="correct horse", hours=hours)

    assert "how long" in drive(core, script)["error"]


def test_an_imported_address_is_checked_too(core: Core, store: ConnectionStore) -> None:
    text = export_connection(Connection("X", Kind.CRCON, "file:///etc", "t"), "correct horse")

    async def script(window: Window) -> dict[str, Any]:
        return await window.ask("import", text=text, password="correct horse")

    assert "http" in drive(core, script)["error"]
    assert store.load() == []


# the command line


def args(*argv: str) -> argparse.Namespace:
    return app.build_parser().parse_args(argv)


def test_without_a_server_the_app_only_shows_the_ui(store: ConnectionStore) -> None:
    assert app.live_source(args(), store) is None
    assert app.opening(args(), None) is None


def test_secrets_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, store: ConnectionStore
) -> None:
    monkeypatch.delenv(PASSWORD_VARIABLE, raising=False)
    with pytest.raises(app.StartError, match=PASSWORD_VARIABLE):
        app.live_source(args("--host", "10.0.0.5", "--port", "7779"), store)
    monkeypatch.setenv(PASSWORD_VARIABLE, "pw")
    source = app.live_source(args("--host", "10.0.0.5", "--port", "7779"), store)
    assert isinstance(source, RconSource)


def test_a_host_needs_its_port(monkeypatch: pytest.MonkeyPatch, store: ConnectionStore) -> None:
    monkeypatch.setenv(PASSWORD_VARIABLE, "pw")
    with pytest.raises(app.StartError, match="--port"):
        app.live_source(args("--host", "10.0.0.5"), store)


def test_a_saved_connection_is_found_by_name(store: ConnectionStore) -> None:
    store.save([Connection("Main", Kind.RCON, "10.0.0.5:7779", "pw")])
    assert isinstance(app.live_source(args("--connection", "Main"), store), RconSource)
    with pytest.raises(app.StartError, match="'Other'"):
        app.live_source(args("--connection", "Other"), store)


def test_an_expired_connection_does_not_start(store: ConnectionStore) -> None:
    store.save([Connection("Old", Kind.RCON, "10.0.0.5:7779", "pw", imported=True, expires=1000)])
    with pytest.raises(app.StartError, match="expired"):
        app.live_source(args("--connection", "Old"), store)


def test_a_missing_ui_build_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app, "ui_folder", lambda: None)
    with pytest.raises(app.StartError, match="npm run build"):
        app.static_files()


def test_a_recording_ends_with_its_match_while_watching_goes_on(tmp_path: Path) -> None:
    async def go() -> Stream:
        stream = Stream()
        stream.start()
        recording = Recording(stream.session, tmp_path / "m.lcast")
        stream.source.put(1)
        stream.source.put(2)
        stream.source.items.put_nowait((frame_on("next_map", 3), []))
        await asyncio.wait_for(asyncio.shield(recording.done), 5)
        stream.source.put(4)
        await until(lambda: stream.source.items.empty())
        assert not stream.session.reason  # still watching
        await stream.finish()
        return stream

    asyncio.run(go())
    reader = RecordingReader(tmp_path / "m.lcast")
    assert reader.complete
    assert len(list(reader.frames())) == 2


def test_the_release_version_is_the_package_version() -> None:
    import tomllib

    import lamacast

    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text("utf-8"))
    assert project["project"]["version"] == lamacast.__version__
