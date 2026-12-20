import argparse
import asyncio
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from websockets.asyncio.client import connect

from lamacast.app import main as app
from lamacast.app.core import Core
from lamacast.cli import PASSWORD_VARIABLE
from lamacast.recording import RecordingReader
from lamacast.service.files import StaticFiles
from lamacast.sources import RconSource, SourceAuthError
from tests.fake_rcon import FakeRconServer


@pytest.fixture
def files(tmp_path: Path) -> StaticFiles:
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<html>app</html>", "utf-8")
    return StaticFiles({"/": ui})


def get(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


def first_message(url: str) -> str:
    async def go() -> str:
        async with connect(url) as client:
            return str(await client.recv())

    return asyncio.run(go())


def test_the_core_serves_the_ui_until_stopped(files: StaticFiles) -> None:
    core = Core(files, port=0)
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


def test_a_taken_port_gives_way_to_another(files: StaticFiles) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        core = Core(files, port=port)
        page = core.start()
        try:
            assert f":{port}/" not in page
            assert get(page)[0] == 200
        finally:
            core.stop()


def test_closing_finishes_the_recording(
    files: StaticFiles, fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    source = RconSource(fake_rcon.host, fake_rcon.port, fake_rcon.password)
    path = tmp_path / "recordings" / "m.lcast"
    core = Core(files, source, interval=0.05, recording=path, port=0)
    core.start()
    try:
        assert core.recording
        time.sleep(0.5)
    finally:
        core.stop()
    assert not core.recording
    reader = RecordingReader(path)
    assert reader.complete
    assert reader.header["map"] == "foy_warfare"
    assert len(list(reader.frames())) > 3


def test_the_stream_needs_the_token_of_this_start(
    files: StaticFiles, fake_rcon: FakeRconServer
) -> None:
    source = RconSource(fake_rcon.host, fake_rcon.port, fake_rcon.password)
    core = Core(files, source, interval=0.05, port=0)
    page = core.start()
    try:
        assert not core.recording
        stream = page.replace("http://", "ws://") + "stream"
        assert '"hello"' in first_message(f"{stream}?token={core.token}")
        assert get(f"{page}stream")[0] == 401
    finally:
        core.stop()


def test_a_rejected_password_stops_the_start(files: StaticFiles, fake_rcon: FakeRconServer) -> None:
    core = Core(files, RconSource(fake_rcon.host, fake_rcon.port, "wrong"), port=0)
    with pytest.raises(SourceAuthError):
        core.start()
    core.stop()
    assert not core._thread.is_alive()


def args(*argv: str) -> argparse.Namespace:
    return app.build_parser().parse_args(argv)


def test_without_a_server_the_app_only_shows_the_ui() -> None:
    assert app.live_source(args()) is None


def test_secrets_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PASSWORD_VARIABLE, raising=False)
    with pytest.raises(app.StartError, match=PASSWORD_VARIABLE):
        app.live_source(args("--host", "10.0.0.5", "--port", "7779"))
    monkeypatch.setenv(PASSWORD_VARIABLE, "pw")
    assert isinstance(app.live_source(args("--host", "10.0.0.5", "--port", "7779")), RconSource)


def test_a_host_needs_its_port(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(PASSWORD_VARIABLE, "pw")
    with pytest.raises(app.StartError, match="--port"):
        app.live_source(args("--host", "10.0.0.5"))


def test_an_unknown_saved_connection_is_named(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(app, "ConnectionStore", lambda keychain: _Empty())
    with pytest.raises(app.StartError, match="'Main'"):
        app.live_source(args("--connection", "Main"))


class _Empty:
    def load(self) -> list[object]:
        return []


def test_a_missing_ui_build_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app, "ui_folder", lambda: None)
    with pytest.raises(app.StartError, match="npm run build"):
        app.static_files()
