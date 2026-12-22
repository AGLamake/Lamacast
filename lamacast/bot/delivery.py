"""Posts a finished recording: as a file if Discord takes it, otherwise as a link."""

import asyncio
import logging
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

import aiohttp
import discord

from lamacast.bot.jobs import Outcome
from lamacast.recording import RecordingError, RecordingReader

log = logging.getLogger(__name__)
TOO_LARGE = 413

ENDINGS = {
    Outcome.MATCH_OVER: "The match is over.",
    Outcome.TIME_LIMIT: "The recording reached its time limit.",
    Outcome.SERVER_LOST: "The connection to the server was lost.",
    Outcome.STOPPED: "The bot was shut down, so the recording stops here.",
    Outcome.FAILED: "The recording stopped because of an error.",
}


async def deliver(
    path: Path,
    outcome: Outcome,
    targets: Sequence[discord.abc.Messageable],
    *,
    mention: str,
    size_limit: int,
    link_base: str | None,
) -> bool:
    """Send to the first target that accepts the message; the file stays on disk either way."""
    summary = await asyncio.to_thread(summarize, path)
    if summary is None:
        text, attach = f"{mention} {ENDINGS[outcome]} Nothing was recorded.", False
    else:
        text = f"{mention} {ENDINGS[outcome]} {summary}"
        attach = path.stat().st_size <= size_limit
    for target in targets:
        try:
            if attach and await send_file(target, text, path):
                return True
            await target.send(text if summary is None else f"{text}\n{where(path, link_base)}")
            return True
        except (discord.DiscordException, aiohttp.ClientError, OSError) as error:
            log.warning("%s: could not be sent: %s", path.name, error)
    return False


async def send_file(target: discord.abc.Messageable, text: str, path: Path) -> bool:
    """False if Discord finds the file too large after all."""
    try:
        await target.send(text, file=discord.File(path))
    except discord.HTTPException as error:
        if error.status != TOO_LARGE:
            raise
        return False
    return True


def where(path: Path, link_base: str | None) -> str:
    if link_base:
        return f"{link_base.rstrip('/')}/{quote(path.name)}"
    return f"The file is too large for Discord; the owner of the bot has it as `{path.name}`."


def summarize(path: Path) -> str | None:
    """Server, map and length of the recording, or None if there is no usable file."""
    try:
        reader = RecordingReader(path)
        minutes = reader.duration / 60_000
    except (OSError, RecordingError):
        return None
    server = discord.utils.escape_markdown(str(reader.header.get("server") or "Unknown server"))
    summary = f"**{server}**, {reader.header.get('map')}, {minutes:.0f} min."
    return summary if reader.complete else f"{summary} The file is cut short."
