"""Writes a .lcast file as the match goes on, one block every half minute."""

import json
import os
import time
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from lamacast import __version__
from lamacast.model import AnyEvent, Frame, event_to_dict
from lamacast.recording.blocks import pack_block
from lamacast.recording.deltas import FrameEncoder

FORMAT_VERSION = 1
SCALE = 10  # centimetres per unit of a stored coordinate
CHUNK_MS = 30_000  # a key row this often; a crash loses at most one chunk


def dump(row: dict[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False, separators=(",", ":"))


class RecordingWriter:
    """Collects frames and events into chunks and appends each finished chunk to the file.

    The file appears with the first chunk, so a recording that never got going leaves nothing
    behind, and a crash leaves a file that reads fine up to the last whole chunk.
    """

    def __init__(self, path: Path | str, *, started: int | None = None) -> None:
        self.path = Path(path)
        self._started = int(time.time() * 1000) if started is None else started
        self._encoder = FrameEncoder(SCALE)
        self._lines: list[str] = []
        self._chunk_start = 0
        self._last_t = -1
        self._waiting: list[AnyEvent] = []
        self._first: Frame | None = None
        self._file: Any = None
        self._closed = False
        self._chunks = 0
        self._created = False

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close("error" if error else "match")

    def write_frame(self, frame: Frame) -> None:
        if frame.t < self._last_t:
            raise ValueError("frames must be written in time order")
        if not self._lines:
            self._start_chunk(frame)
        elif frame.t - self._chunk_start >= CHUNK_MS:
            self._flush()
            self._start_chunk(frame)
        else:
            self._lines.append(dump(self._encoder.delta(frame)))
        self._last_t = frame.t

    def write_event(self, event: AnyEvent) -> None:
        """Events go in once, in the chunk that is open when they arrive."""
        if self._lines:
            self._lines.append(dump({"k": "event", **event_to_dict(event)}))
        else:
            self._waiting.append(event)

    def close(self, reason: str = "match") -> None:
        if self._closed:
            return
        self._closed = True
        if self._lines:
            self._flush()
            self._append(
                pack_block([dump({"k": "end", "t": self._last_t, "reason": reason})], self._last_t)
            )
        if self._file is not None:
            self._file.close()

    def _start_chunk(self, frame: Frame) -> None:
        self._chunk_start = frame.t
        self._first = self._first or frame
        self._lines = [dump(self._encoder.key(frame))]
        for event in self._waiting:
            self.write_event(event)
        self._waiting.clear()

    def _flush(self) -> None:
        t = self._chunk_start
        if self._file is None:
            self._append(pack_block([dump(self._head())], 0))
        self._append(pack_block(self._lines, t))
        self._chunks += 1
        self._lines = []

    def _head(self) -> dict[str, Any]:
        first = self._first
        assert first is not None
        return {
            "k": "head",
            "format": "lcast",
            "version": FORMAT_VERSION,
            "app": f"lamacast {__version__}",
            "started": self._started,
            "game": "hll",
            "scale": SCALE,
            "server": first.session.server_name,
            "map": first.session.map_name,
        }

    def _append(self, block: bytes) -> None:
        """Write a whole block and push it to disk."""
        try:
            if self._file is None:
                self._file = self.path.open("xb")  # never over somebody's recording
                self._created = True
            self._file.write(block)
            self._file.flush()
            os.fsync(self._file.fileno())
        except OSError:
            self._abandon()
            raise

    def _abandon(self) -> None:
        """After a write error the recording is over; a file with no whole chunk is removed."""
        self._closed = True
        if self._file is not None:
            self._file.close()
            self._file = None
        if self._created and self._chunks == 0:
            self.path.unlink(missing_ok=True)
