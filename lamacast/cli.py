"""The `lamacast` command: record a match without a window, convert old recordings."""

import argparse
import asyncio
import contextlib
import getpass
import os
import sys
from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from pathlib import Path

from lamacast.model import MatchEnd
from lamacast.recording import RecordingReader, RecordingWriter
from lamacast.recording.convert import convert_all, expand
from lamacast.service import BackgroundRecorder, LivePacing, ObservationSession, Update
from lamacast.sources import RconSource, Source, SourceError

PASSWORD_VARIABLE = "LAMACAST_RCON_PASSWORD"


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

    convert = commands.add_parser("convert", help="convert prototype .jsonl recordings to .lcast")
    convert.add_argument("paths", nargs="+", type=Path, help="files, or folders with .jsonl files")
    convert.add_argument(
        "-o", "--out", type=Path, help="folder for the results (default: beside the source)"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "convert":
        return 1 if convert_all(expand(args.paths), args.out) else 0
    return run_record(args)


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
