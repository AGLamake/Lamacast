"""Replay source: plays a .lcast file through the same calls as the live source."""

from collections.abc import Iterator
from pathlib import Path

from lamacast.model import AnyEvent, Frame
from lamacast.recording import RecordingError, RecordingReader
from lamacast.sources.errors import SourceEndedError, SourceError


class RecordingSource:
    """Hands out the frames of a recording one by one, and the events that came with them."""

    def __init__(self, path: Path | str) -> None:
        try:
            self._reader = RecordingReader(path)
        except (OSError, RecordingError) as error:
            raise SourceError(f"cannot open the recording: {error}") from None
        self._events = self._reader.events()
        self._frames: Iterator[Frame] = self._reader.frames()
        self._now = -1
        self._next_event = 0

    @property
    def duration(self) -> int:
        return self._reader.duration

    def seek(self, t: int) -> None:
        """Continue from the frame at or before `t`; events before it are not repeated."""
        self._frames = self._reader.frames_from(t)
        self._now = -1
        self._next_event = sum(1 for event in self._events if event.t < t)

    async def read_frame(self) -> Frame:
        frame = next(self._frames, None)
        if frame is None:
            raise SourceEndedError("the recording is over")
        self._now = frame.t
        return frame

    async def read_events(self) -> list[AnyEvent]:
        """Events up to the time of the last frame read, each delivered once."""
        start = self._next_event
        while (
            self._next_event < len(self._events) and self._events[self._next_event].t <= self._now
        ):
            self._next_event += 1
        return self._events[start : self._next_event]
