"""Writes the recording on a thread of its own, so the disk never holds up the stream."""

import asyncio
import logging

from lamacast.model import AnyEvent, Frame
from lamacast.recording import RecordingWriter

log = logging.getLogger(__name__)
QUEUE_SIZE = 1000

Item = tuple[Frame, list[AnyEvent]]


class BackgroundRecorder:
    """Takes frames and events from the stream and gives them to the writer in order.

    `close()` waits until everything handed over is on disk and the end row is written.
    A disk error stops the recording but not the stream; it is kept in `error`.
    """

    def __init__(self, writer: RecordingWriter) -> None:
        self._writer = writer
        self._queue: asyncio.Queue[Item | None] = asyncio.Queue(QUEUE_SIZE)
        self._task: asyncio.Task[None] | None = None
        self.error: OSError | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._work())

    async def submit(self, frame: Frame, events: list[AnyEvent]) -> None:
        await self._queue.put((frame, events))

    async def close(self, reason: str = "match") -> None:
        """Finish the queue, write the end of the file and stop."""
        if self._task is None:
            return
        await self._queue.put(None)
        await self._task
        self._task = None
        await asyncio.to_thread(self._close_writer, reason)

    async def _work(self) -> None:
        while (item := await self._queue.get()) is not None:
            if self.error is None:
                await asyncio.to_thread(self._write, *item)

    def _write(self, frame: Frame, events: list[AnyEvent]) -> None:
        try:
            self._writer.write_frame(frame)
            for event in events:
                self._writer.write_event(event)
        except OSError as error:
            log.error("recording stopped: %s", error)
            self.error = error

    def _close_writer(self, reason: str) -> None:
        try:
            self._writer.close(reason)
        except OSError as error:
            log.error("recording could not be finished: %s", error)
            self.error = self.error or error
