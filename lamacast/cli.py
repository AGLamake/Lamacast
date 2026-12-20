"""The `lamacast` command: record or stream a match, convert and export recordings."""

import argparse
import asyncio
import contextlib
import getpass
import os
import secrets
import sys
from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from pathlib import Path

from lamacast.model import MatchEnd
from lamacast.recording import RecordingError, RecordingReader, RecordingWriter
from lamacast.recording.convert import convert_all, expand
from lamacast.recording.textlog import render_log, timezone_of
from lamacast.service import (
    BackgroundRecorder,
    LivePacing,
    ObservationSession,
    Pacing,
    ReplayPacing,
    StreamHub,
    StreamServer,
    Update,
)
from lamacast.service.server import DEFAULT_PORT, is_loopback
from lamacast.sources import RconSource, RecordingSource, Source, SourceError

PASSWORD_VARIABLE = "LAMACAST_RCON_PASSWORD"
TOKEN_VARIABLE = "LAMACAST_STREAM_TOKEN"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lamacast", description="Hell Let Loose live map and replays"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    record = commands.add_parser("record", help="record the running match of a server")
    record.add_argument("--host", required=True, help="server address")
    record.add_argument("--port", type=int, required=True, help="RCON port")
    record.add_argument(
        "-o", "--out", type=Path, default=Path("recordings"), help="folder for the recording"
    )
    record.add_argument("--interval", type=float, default=1.0, help="seconds between polls")
    record.epilog = f"The RCON password is read from {PASSWORD_VARIABLE} or asked for."

    serve = commands.add_parser("serve", help="stream a live server or a recording over WebSocket")
    what = serve.add_mutually_exclusive_group(required=True)
    what.add_argument("--host", help="server address, for a live stream")
    what.add_argument("--replay", type=Path, help="a .lcast file to stream")
    serve.add_argument("--port", type=int, help="RCON port")
    serve.add_argument("--interval", type=float, default=1.0, help="seconds between polls")
    serve.add_argument(
        "--speed", type=float, default=1.0, help="replay speed; 0 sends the recording at once"
    )
    serve.add_argument(
        "--listen", default="127.0.0.1", help="address to listen on (default: this computer only)"
    )
    serve.add_argument("--listen-port", type=int, default=DEFAULT_PORT, help="port to listen on")
    serve.add_argument(
        "--allow-origin",
        action="append",
        default=[],
        metavar="URL",
        help="a web page allowed to connect, e.g. http://localhost:5173; may be repeated",
    )
    serve.epilog = (
        f"The RCON password is read from {PASSWORD_VARIABLE} or asked for. Clients must bring "
        f"the token from {TOKEN_VARIABLE}, if it is set; when listening beyond this computer "
        "without it, a token is made up and printed."
    )

    convert = commands.add_parser("convert", help="convert prototype .jsonl recordings to .lcast")
    convert.add_argument("paths", nargs="+", type=Path, help="files, or folders with .jsonl files")
    convert.add_argument(
        "-o", "--out", type=Path, help="folder for the results (default: beside the source)"
    )

    export = commands.add_parser("export-log", help="write the text log of a recording")
    export.add_argument("recording", type=Path, help="a .lcast file")
    export.add_argument(
        "-o", "--out", type=Path, help="the log file (default: beside the recording)"
    )
    export.add_argument(
        "--utc-offset",
        type=float,
        help="hours from UTC for the times in the log (default: this computer's time zone)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "serve":
        if args.host and args.port is None:
            parser.error("--host needs --port")
        return run_serve(args)
    if args.command == "convert":
        return 1 if convert_all(expand(args.paths), args.out) else 0
    if args.command == "export-log":
        return run_export(args)
    return run_record(args)


def run_export(args: argparse.Namespace) -> int:
    try:
        reader = RecordingReader(args.recording)
    except (OSError, RecordingError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    tz = (
        datetime.now().astimezone().tzinfo
        if args.utc_offset is None
        else timezone_of(args.utc_offset)
    )
    out = args.out or args.recording.with_suffix(".log.txt")
    lines = list(render_log(reader, tz or UTC))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"saved {out}: {len(lines) - 1} lines")
    return 0


def run_record(args: argparse.Namespace) -> int:
    password = os.environ.get(PASSWORD_VARIABLE) or getpass.getpass("RCON password: ")
    source = RconSource(args.host, args.port, password)
    path = args.out / f"match_{datetime.now():%Y%m%d_%H%M%S}.lcast"
    try:
        asyncio.run(record(source, path, args.interval))
    except KeyboardInterrupt:
        pass  # the recording was finished while stopping
    except SourceError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    report(path)
    return 0


async def record(
    connection: AbstractAsyncContextManager[Source], path: Path, interval: float
) -> None:
    """Record until the match ends or the task is cancelled; the file is always finished."""
    async with connection as source:
        path.parent.mkdir(parents=True, exist_ok=True)
        session = ObservationSession(
            source,
            recorder=BackgroundRecorder(RecordingWriter(path)),
            pacing=LivePacing(interval),
        )
        updates = session.subscribe()
        runner = asyncio.create_task(session.run())
        print(f"recording to {path}, Ctrl+C to stop")
        try:
            first = None
            async for update in updates:
                first = first or update.frame.session.map_name
                if match_is_over(update, first):
                    session.stop()
            await runner
        finally:
            session.stop()
            with contextlib.suppress(asyncio.CancelledError):
                await runner


def run_serve(args: argparse.Namespace) -> int:
    token = os.environ.get(TOKEN_VARIABLE)
    if not token and not is_loopback(args.listen):
        token = secrets.token_urlsafe(24)
    try:
        connection, pacing, kind = open_source(args)
        asyncio.run(
            serve(
                connection,
                pacing,
                kind,
                host=args.listen,
                port=args.listen_port,
                token=token,
                origins=args.allow_origin,
            )
        )
    except KeyboardInterrupt:
        pass  # clients were told the stream ended
    except SourceError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"error: cannot listen on {args.listen}:{args.listen_port}: {error}", file=sys.stderr)
        return 1
    return 0


def open_source(
    args: argparse.Namespace,
) -> tuple[AbstractAsyncContextManager[Source], Pacing, str]:
    if args.replay:
        recording = RecordingSource(args.replay)
        return contextlib.nullcontext(recording), ReplayPacing(args.speed), "replay"
    password = os.environ.get(PASSWORD_VARIABLE) or getpass.getpass("RCON password: ")
    return RconSource(args.host, args.port, password), LivePacing(args.interval), "live"


async def serve(
    connection: AbstractAsyncContextManager[Source],
    pacing: Pacing,
    kind: str,
    *,
    host: str,
    port: int,
    token: str | None = None,
    origins: Sequence[str] = (),
) -> None:
    """Stream until the source ends or the task is cancelled; clients always hear the end."""
    async with connection as source:
        session = ObservationSession(source, pacing=pacing)
        hub = StreamHub(session)
        async with StreamServer(
            hub, kind, host=host, port=port, token=token, origins=origins
        ) as server:
            print(f"streaming at {server.url}, Ctrl+C to stop", flush=True)
            if not is_loopback(host):
                print("anyone who can reach this address and has the token sees the live map")
            runner = asyncio.create_task(session.run())
            relay = asyncio.create_task(hub.run())
            try:
                # Shielded, so Ctrl+C stops the session cleanly instead of cancelling it.
                await asyncio.shield(runner)
            finally:
                session.stop()
                try:
                    await runner
                finally:
                    await relay


def match_is_over(update: Update, map_name: str) -> bool:
    """The log says the match ended, or the server has already moved to another map."""
    return update.frame.session.map_name != map_name or any(
        isinstance(event, MatchEnd) for event in update.events
    )


def report(path: Path) -> None:
    if not path.exists():
        print("nothing was recorded")
        return
    reader = RecordingReader(path)
    minutes = reader.duration / 60_000
    print(f"saved {path}: {path.stat().st_size / 1_000_000:.1f} MB, {minutes:.1f} min")


if __name__ == "__main__":
    sys.exit(main())
