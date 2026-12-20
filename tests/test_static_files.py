import asyncio
import logging
from pathlib import Path

import pytest

from lamacast.service import StreamServer
from lamacast.service.files import StaticFiles


@pytest.fixture
def files(tmp_path: Path) -> StaticFiles:
    ui = tmp_path / "ui"
    (ui / "assets").mkdir(parents=True)
    (ui / "index.html").write_text("<html>app</html>", "utf-8")
    (ui / "assets" / "index-abc.js").write_text("run()", "utf-8")
    maps = tmp_path / "maps"
    maps.mkdir()
    (maps / "Foy.png").write_bytes(b"\x89PNG")
    (tmp_path / "secret.txt").write_text("nope", "utf-8")
    return StaticFiles({"/": ui, "/maps/": maps})


def test_the_bare_path_is_the_page(files: StaticFiles) -> None:
    page = files.get("/")
    assert page is not None
    assert page.body == b"<html>app</html>"
    assert page.content_type == "text/html; charset=utf-8"
    assert page.cache == "no-cache"


def test_assets_named_by_content_may_be_kept(files: StaticFiles) -> None:
    asset = files.get("/assets/index-abc.js")
    assert asset is not None
    assert asset.content_type.startswith("text/javascript")
    assert "immutable" in asset.cache


def test_a_longer_prefix_takes_its_own_folder(files: StaticFiles) -> None:
    picture = files.get("/maps/Foy.png")
    assert picture is not None
    assert picture.content_type == "image/png"


@pytest.mark.parametrize(
    "path",
    [
        "/missing.js",
        "/assets/",
        "/../secret.txt",
        "/maps/../secret.txt",
        "/maps/..\\secret.txt",
        "/assets//index-abc.js",
        "/./index.html",
        "relative.html",
    ],
)
def test_nothing_outside_the_folders_is_given(files: StaticFiles, path: str) -> None:
    assert files.get(path) is None


async def fetch(port: int, path: str, host: str | None = None) -> tuple[int, bytes]:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"GET {path} HTTP/1.1\r\nHost: {host or f'127.0.0.1:{port}'}\r\n\r\n".encode())
    status = int((await reader.readline()).split()[1])
    rest = await reader.read()
    writer.close()
    return status, rest.partition(b"\r\n\r\n")[2]


def serve(files: StaticFiles, path: str, host: str | None = None) -> tuple[int, bytes]:
    async def go() -> tuple[int, bytes]:
        async with StreamServer(None, "live", port=0, files=files) as server:
            return await fetch(server.port, path, host.format(port=server.port) if host else None)

    return asyncio.run(go())


def test_the_server_hands_out_the_page_and_the_pictures(files: StaticFiles) -> None:
    assert serve(files, "/") == (200, b"<html>app</html>")
    assert serve(files, "/maps/Foy.png?v=2") == (200, b"\x89PNG")


def test_escaped_paths_are_unescaped_before_the_check(files: StaticFiles) -> None:
    assert serve(files, "/maps/%46oy.png")[0] == 200
    assert serve(files, "/maps/..%2fsecret.txt")[0] == 404
    assert serve(files, "/%2e%2e/secret.txt")[0] == 404


def test_files_are_refused_to_an_unknown_host(files: StaticFiles) -> None:
    assert serve(files, "/", host="attacker.example:{port}")[0] == 403
    assert serve(files, "/", host="localhost:{port}")[0] == 200


def test_without_a_hub_there_is_no_stream(files: StaticFiles) -> None:
    assert serve(files, "/stream")[0] == 404


def test_without_files_only_the_stream_is_there(caplog: pytest.LogCaptureFixture) -> None:
    async def go() -> int:
        async with StreamServer(None, "live", port=0) as server:
            return (await fetch(server.port, "/"))[0]

    caplog.set_level(logging.INFO)
    assert asyncio.run(go()) == 404
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
