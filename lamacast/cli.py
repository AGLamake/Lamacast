"""The `lamacast` command: record or stream a match, run the bot, convert and export recordings."""

import argparse
import asyncio
import contextlib
import getpass
import logging
import os
import secrets
import sys
from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from pathlib import Path

from lamacast.recording import RecordingError, RecordingReader
from lamacast.recording.convert import convert_all, expand
from lamacast.recording.textlog import render_log, timezone_of
from lamacast.service import (
    LivePacing,
    ObservationSession,
    Pacing,
    PublicView,
    ReplayPacing,
    StreamHub,
    StreamServer,
    TeamView,
    View,
)
from lamacast.service.match import record_match
from lamacast.service.server import DEFAULT_PORT, is_loopback
from lamacast.service.views import PUBLIC_DELAY
from lamacast.sources import CrconSource, RconSource, RecordingSource, Source, SourceError

PASSWORD_VARIABLE = "LAMACAST_RCON_PASSWORD"
CRCON_TOKEN_VARIABLE = "LAMACAST_CRCON_TOKEN"
SECRETS_HELP = (
    f"The RCON password is read from {PASSWORD_VARIABLE}, the CRCON token from "
    f"{CRCON_TOKEN_VARIABLE}; either is asked for if not set."
)
TOKEN_VARIABLE = "LAMACAST_STREAM_TOKEN"
DISCORD_TOKEN_VARIABLE = "LAMACAST_DISCORD_TOKEN"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lamacast", description="Hell Let Loose live map and replays"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    record = commands.add_parser("record", help="record the running match of a server")
    server = record.add_mutually_exclusive_group(required=True)
    server.add_argument("--host", help="server address, read over RCON")
    server.add_argument("--crcon", metavar="URL", help="CRCON address, read with a view-only token")
    record.add_argument("--port", type=int, help="RCON port")
    record.add_argument(
        "-o", "--out", type=Path, default=Path("recordings"), help="folder for the recording"
    )
    record.add_argument(
        "--interval", type=float, help="seconds between polls (default: 1, through CRCON 2)"
    )
    record.epilog = SECRETS_HELP

    serve = commands.add_parser("serve", help="stream a live server or a recording over WebSocket")
    what = serve.add_mutually_exclusive_group(required=True)
    what.add_argument("--host", help="server address, for a live stream over RCON")
    what.add_argument("--crcon", metavar="URL", help="CRCON address, for a live stream through it")
    what.add_argument("--replay", type=Path, help="a .lcast file to stream")
    serve.add_argument("--port", type=int, help="RCON port")
    serve.add_argument(
        "--interval", type=float, help="seconds between polls (default: 1, through CRCON 2)"
    )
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
    view = serve.add_mutually_exclusive_group()
    view.add_argument(
        "--public",
        nargs="?",
        type=float,
        const=PUBLIC_DELAY / 60,
        metavar="MINUTES",
        help="stream both teams this much later (3 to 60, default: 5), without spawn points, "
        "chat, admin actions and player ids",
    )
    view.add_argument(
        "--team-of",
        metavar="PLAYER_ID",
        help="stream without delay, but only what the team of this player knows",
    )
    serve.epilog = (
        f"{SECRETS_HELP} Clients must bring "
        f"the token from {TOKEN_VARIABLE}, if it is set; when listening beyond this computer "
        "without it, a token is made up and printed."
    )

    bot = commands.add_parser("bot", help="run the Discord bot that records matches on request")
    bot.add_argument(
        "-o", "--out", type=Path, default=Path("recordings"), help="folder for the recordings"
    )
    bot.add_argument(
        "--link-base",
        metavar="URL",
        help="where that folder is published; files too large for Discord are posted as links",
    )
    bot.add_argument(
        "--max-recordings", type=int, default=5, help="matches recorded at once (default: 5)"
    )
    bot.add_argument(
        "--allow-local", action="store_true", help="also record servers in the bot's own network"
    )
    bot.epilog = f"The bot token is read from {DISCORD_TOKEN_VARIABLE}, or asked for if not set."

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
    if getattr(args, "host", None) and args.port is None:
        parser.error("--host needs --port")
    if args.command == "serve":
        try:
            view = stream_view(args)
        except ValueError as error:
            parser.error(str(error))
        return run_serve(args, view)
    if args.command == "bot":
        return run_bot(args)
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
    source = live_source(args)
    path = args.out / f"match_{datetime.now():%Y%m%d_%H%M%S}.lcast"
    try:
        asyncio.run(record(source, path, poll_interval(args)))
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
        print(f"recording to {path}, Ctrl+C to stop")
        await record_match(source, path, interval)


def run_bot(args: argparse.Namespace) -> int:
    try:
        import discord

        from lamacast.bot import client
        from lamacast.bot.jobs import Jobs
    except ImportError:
        print('error: the bot needs discord.py: pip install "lamacast[bot]"', file=sys.stderr)
        return 1
    token = os.environ.get(DISCORD_TOKEN_VARIABLE) or getpass.getpass("Discord bot token: ")
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    jobs = Jobs(args.out, limit=args.max_recordings, allow_local=args.allow_local)
    try:
        asyncio.run(client.run_bot(client.Bot(jobs, link_base=args.link_base), token))
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass  # the recordings were finished and posted while stopping
    except discord.LoginFailure:
        print("error: Discord rejected the bot token", file=sys.stderr)
        return 1
    return 0


def stream_view(args: argparse.Namespace) -> View | None:
    if args.public is not None:
        return PublicView(args.public * 60)
    return TeamView(args.team_of) if args.team_of else None


def run_serve(args: argparse.Namespace, view: View | None = None) -> int:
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
                view=view,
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
    return live_source(args), LivePacing(poll_interval(args)), "live"


def live_source(args: argparse.Namespace) -> AbstractAsyncContextManager[Source]:
    """The game server over RCON or through CRCON; secrets never come from the command line."""
    if args.crcon:
        token = os.environ.get(CRCON_TOKEN_VARIABLE) or getpass.getpass("CRCON token: ")
        return CrconSource(args.crcon, token)
    password = os.environ.get(PASSWORD_VARIABLE) or getpass.getpass("RCON password: ")
    return RconSource(args.host, args.port, password)


def poll_interval(args: argparse.Namespace) -> float:
    """Each poll of CRCON's player list is a request to the game server, so ask it less often."""
    return float(args.interval or (2.0 if args.crcon else 1.0))


async def serve(
    connection: AbstractAsyncContextManager[Source],
    pacing: Pacing,
    kind: str,
    *,
    host: str,
    port: int,
    token: str | None = None,
    origins: Sequence[str] = (),
    view: View | None = None,
) -> None:
    """Stream until the source ends or the task is cancelled; clients always hear the end."""
    async with connection as source:
        session = ObservationSession(source, pacing=pacing)
        hub = StreamHub(session, view=view)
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


def report(path: Path) -> None:
    if not path.exists():
        print("nothing was recorded")
        return
    reader = RecordingReader(path)
    minutes = reader.duration / 60_000
    print(f"saved {path}: {path.stat().st_size / 1_000_000:.1f} MB, {minutes:.1f} min")


if __name__ == "__main__":
    sys.exit(main())
