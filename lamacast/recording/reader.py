"""Reads a .lcast file: finds blocks from their headers and unpacks only the ones it needs."""

import bisect
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from lamacast.model import AnyEvent, Frame, event_from_dict
from lamacast.recording.blocks import (
    MIN_BLOCK,
    PREFIX,
    BlockInfo,
    RecordingError,
    RecordingVersionError,
    parse_prefix,
    unpack_block,
)
from lamacast.recording.deltas import FrameDecoder
from lamacast.recording.writer import FORMAT_VERSION

BROKEN_ROW = (KeyError, TypeError, ValueError, IndexError)


class RecordingReader:
    """Opens a recording by reading block headers only; the file is never loaded whole.

    A file cut off in the middle of a block, or one that never got its end row, reads fine up
    to the last whole block.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._blocks = self._scan()
        if not self._blocks:
            raise RecordingError("not a Lamacast recording")
        self.header = self._read_header()
        self._chunks = self._blocks[1:]
        self._ended = self._has_end_row()
        if self._ended:
            self._chunks = self._chunks[:-1]
        self._starts = [block.t for block in self._chunks]
        self.scale = int(self.header["scale"])

    @property
    def complete(self) -> bool:
        """False when the recording was cut off before its end row."""
        return self._ended

    @property
    def duration(self) -> int:
        """Time of the last frame in ms; 0 for an empty recording."""
        last = self._last_frame()
        return last.t if last else 0

    def frame_at(self, t: int) -> Frame | None:
        """The last frame at or before `t`, or the first one if `t` is before the start."""
        for frame in self.frames_from(t):
            return frame
        return None

    def frames_from(self, t: int = 0) -> Iterator[Frame]:
        """Frames from the one at or before `t` to the end, reading one chunk at a time."""
        index = max(bisect.bisect_right(self._starts, t) - 1, 0)
        shown = False
        for i in range(index, len(self._chunks)):
            frames = self._frames_of(i)
            if not shown:
                before = [f for f in frames if f.t <= t]
                frames = before[-1:] + [f for f in frames if f.t > t] if before else frames
                shown = bool(frames)
            yield from frames

    def frames(self) -> Iterator[Frame]:
        return self.frames_from(0)

    def events(self) -> list[AnyEvent]:
        """Every event of the recording, oldest first. They sit in whichever chunk was open
        when they arrived, so all chunks are read and sorted."""
        found: list[AnyEvent] = []
        for i in range(len(self._chunks)):
            for row in self._rows(i):
                if row.get("k") == "event" and (event := self._event(row)):
                    found.append(event)
        return sorted(found, key=lambda event: event.t)

    def _frames_of(self, index: int) -> list[Frame]:
        decoder = FrameDecoder(self.scale)
        frames = []
        for row in self._rows(index):
            if row.get("k") not in ("key", "frame"):
                continue
            try:
                frames.append(decoder.apply(row))
            except BROKEN_ROW:
                break  # the rest of this chunk cannot be trusted
        return frames

    def _last_frame(self) -> Frame | None:
        for index in range(len(self._chunks) - 1, -1, -1):
            if frames := self._frames_of(index):
                return frames[-1]
        return None

    def _event(self, row: dict[str, Any]) -> AnyEvent | None:
        try:
            return event_from_dict(row)
        except ValueError:
            return None

    def _rows(self, index: int) -> list[dict[str, Any]]:
        """Rows of one chunk; a damaged chunk has none."""
        try:
            return self._decode(self._read_block(self._chunks[index]))
        except RecordingError:
            return []

    def _scan(self) -> list[BlockInfo]:
        blocks = []
        with self.path.open("rb") as file:
            end = file.seek(0, 2)
            offset = 0
            while offset + MIN_BLOCK <= end:
                file.seek(offset)
                info = parse_prefix(file.read(PREFIX), offset)
                if info is None or info.size < MIN_BLOCK or offset + info.size > end:
                    break
                blocks.append(info)
                offset += info.size
        return blocks

    def _read_block(self, info: BlockInfo) -> list[str]:
        with self.path.open("rb") as file:
            file.seek(info.offset)
            return unpack_block(file.read(info.size))

    @staticmethod
    def _decode(lines: list[str]) -> list[dict[str, Any]]:
        rows = []
        for line in lines:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append(row)
        return rows

    def _read_header(self) -> dict[str, Any]:
        rows = self._decode(self._read_block(self._blocks[0]))
        if not rows or rows[0].get("k") != "head" or rows[0].get("format") != "lcast":
            raise RecordingError("not a Lamacast recording")
        header = rows[0]
        version = header.get("version")
        if not isinstance(version, int):
            raise RecordingError("the recording has no version")
        if version > FORMAT_VERSION:
            raise RecordingVersionError("this recording is newer than Lamacast: please update")
        return header

    def _has_end_row(self) -> bool:
        if len(self._blocks) < 2:
            return False
        try:
            rows = self._decode(self._read_block(self._blocks[-1]))
        except RecordingError:
            return False
        return bool(rows) and rows[0].get("k") == "end"
