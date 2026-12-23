"""`lamacast-app`: the desktop app, started by a double click or with a server to watch."""

import argparse
import logging
import os
import sys
import webbrowser
from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from pathlib import Path

from lamacast.app import updates
from lamacast.app.control import Control, ControlError
from lamacast.app.core import Core, Opening
from lamacast.app.paths import data_dir, ui_folder
from lamacast.cli import CRCON_TOKEN_VARIABLE, PASSWORD_VARIABLE
from lamacast.connections import (
    Connection,
    ConnectionsError,
    ConnectionStore,
    ExpiredError,
    system_keychain,
)
from lamacast.service.files import StaticFiles
from lamacast.sources import CrconSource, RconSource, Source

log = logging.getLogger("lamacast.app")


class StartError(Exception):
    """The app cannot start; the message is for the person who started it."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lamacast-app", description="Lamacast in a window")
    server = parser.add_mutually_exclusive_group()
    server.add_argument("--connection", metavar="NAME", help="a saved connection to watch")
    server.add_argument("--host", help="server address, read over RCON")
    server.add_argument("--crcon", metavar="URL", help="CRCON address, read with a view-only token")
    parser.add_argument("--port", type=int, help="RCON port")
    parser.add_argument("--no-record", action="store_true", help="watch without recording")
    parser.epilog = (
        f"Without a saved connection the RCON password is read from {PASSWORD_VARIABLE}, "
        f"the CRCON token from {CRCON_TOKEN_VARIABLE}."
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    updates.handle_setup()  # before the arguments: the installer passes its own
    args = build_parser().parse_args(argv)
    data = data_dir()
    data.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=data / "app.log",
        filemode="w",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("websockets").setLevel(logging.WARNING)  # a line for every file served
    try:
        run(args, data)
    except StartError as error:
        log.error("%s", error)
        tell(str(error))
        return 1
    return 0


def run(args: argparse.Namespace, data: Path) -> None:
    from lamacast.app import window  # pywebview is loaded only when a window is due

    if not window.has_webview2():
        webbrowser.open(window.WEBVIEW2_DOWNLOAD)
        raise StartError(window.text("no_webview2"))
    store = ConnectionStore(data / "connections.json", keychain=system_keychain())
    until = saved_connection(store, args.connection).expires if args.connection else None
    core = Core(static_files(), store, data / "recordings")
    try:
        page = core.start(opening(args, live_source(args, store), until))
    except (ControlError, OSError) as error:
        raise StartError(f"Lamacast could not start: {error}") from None
    log.info("serving %s", page)
    updater = updates.Updater()
    updater.start()
    try:
        window.show(f"{page}?app#token={core.token}", core, data / "webview")
    finally:
        core.stop()
        updater.apply_on_exit()


def opening(
    args: argparse.Namespace,
    source: AbstractAsyncContextManager[Source] | None,
    until: int | None = None,
) -> Opening | None:
    """Watch, and unless told otherwise record, the server named on the command line."""
    if source is None:
        return None
    name = args.connection or args.crcon or f"{args.host}:{args.port}"
    interval = 2.0 if isinstance(source, CrconSource) else 1.0

    async def watch(control: Control) -> None:
        await control.watch(name, source, interval, until=until)
        if not args.no_record:
            await control.record()

    return watch


def static_files() -> StaticFiles:
    ui = ui_folder()
    if ui is None:
        raise StartError("The web UI is not built: run `npm run build` in web/.")
    return StaticFiles({"/": ui})


def live_source(
    args: argparse.Namespace, store: ConnectionStore
) -> AbstractAsyncContextManager[Source] | None:
    """The server to watch, if one was named; secrets come from the store or the environment."""
    if args.connection:
        try:
            return saved_connection(store, args.connection).source()
        except ExpiredError as error:
            raise StartError(str(error)) from None
    if args.crcon:
        return CrconSource(args.crcon, secret(CRCON_TOKEN_VARIABLE))
    if args.host:
        if args.port is None:
            raise StartError("--host needs --port")
        return RconSource(args.host, args.port, secret(PASSWORD_VARIABLE))
    return None


def saved_connection(store: ConnectionStore, name: str) -> Connection:
    try:
        connections = store.load()
    except ConnectionsError as error:
        raise StartError(f"Saved connections cannot be read: {error}") from None
    for connection in connections:
        if connection.name == name:
            return connection
    raise StartError(f"There is no saved connection named {name!r}.")


def secret(variable: str) -> str:
    value = os.environ.get(variable)
    if not value:
        raise StartError(f"Set {variable}, or save the connection.")
    return value


def tell(message: str) -> None:
    """Started by a double click there is no console, so a message box says it."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "Lamacast", 0x10)
    elif sys.stderr:
        print(f"error: {message}", file=sys.stderr)
