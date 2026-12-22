"""Records one match: from the moment it is asked for until the match is over."""

import asyncio
import contextlib
from pathlib import Path

from lamacast.model import MatchEnd
from lamacast.recording import RecordingWriter
from lamacast.service.pacing import LivePacing
from lamacast.service.recorder import BackgroundRecorder
from lamacast.service.session import ObservationSession
from lamacast.service.update import Update
from lamacast.sources import Source


async def record_match(source: Source, path: Path, interval: float) -> None:
    """Record until the match ends or the task is cancelled; the file is always finished."""
    session = ObservationSession(
        source,
        recorder=BackgroundRecorder(RecordingWriter(path)),
        pacing=LivePacing(interval),
    )
    updates = session.subscribe()
    runner = asyncio.create_task(session.run())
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
