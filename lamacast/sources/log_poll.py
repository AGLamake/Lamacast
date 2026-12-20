"""Polling of GetAdminLog: windows that overlap, lines that are never delivered twice."""

import math
from dataclasses import dataclass, field
from typing import Any

from lamacast.model import AnyEvent
from lamacast.sources.log_parse import parse_event, split_line

Key = tuple[int, str]


@dataclass
class LogPoller:
    """Decides how far back to ask and which of the answered lines are new.

    The server only answers "the last N seconds", so a window that reaches past the previous
    poll covers late lines, and an outage is bridged by asking for as long as it lasted.
    """

    overlap: int = 10
    max_window: int = 300
    quiet_start: bool = False  # the first answer is history from before we came: only remember it
    _last_poll: float | None = None
    _delivered: dict[Key, int] = field(default_factory=dict)
    _horizon: int = 0  # lines older than this were forgotten, so they could only come twice

    def window(self, now: float) -> int:
        """Seconds to ask for at monotonic time `now`."""
        if self._last_poll is None:
            return self.overlap
        silence = math.ceil(now - self._last_poll)
        return min(silence + self.overlap, self.max_window)

    def accept(self, entries: list[Any], now: float, t: int) -> list[AnyEvent]:
        """Events from `entries` not delivered before; `t` is the recording clock now, in ms."""
        first = self._last_poll is None
        self._last_poll = now
        fresh = self._fresh(entries)
        events = [] if first and self.quiet_start else self._timed(fresh, t)
        self._forget_old()
        return events

    def _fresh(self, entries: list[Any]) -> list[tuple[int, str]]:
        """Lines seen more often than before; the same text in one second counts per copy."""
        seen: dict[Key, int] = {}
        fresh = []
        for entry in entries:
            line = split_line(entry.get("message", "")) if isinstance(entry, dict) else None
            if line is None or line[0] < self._horizon:
                continue
            seen[line] = seen.get(line, 0) + 1
            if seen[line] > self._delivered.get(line, 0):
                fresh.append(line)
        for key, count in seen.items():
            self._delivered[key] = max(count, self._delivered.get(key, 0))
        return fresh

    def _timed(self, fresh: list[tuple[int, str]], t: int) -> list[AnyEvent]:
        """The newest new line gets `t`; older ones keep their distance from it in server time.

        The server clock may be off, so only the gaps between its timestamps are trusted.
        """
        newest = max((seconds for seconds, _ in fresh), default=0)
        events = []
        for seconds, body in fresh:
            line_t = max(0, t - (newest - seconds) * 1000)
            event = parse_event(seconds, body, line_t)
            if event is not None:
                events.append(event)
        return events

    def _forget_old(self) -> None:
        """A line older than the largest window can never be answered again, drop its count."""
        if not self._delivered:
            return
        horizon = max(seconds for seconds, _ in self._delivered) - self.max_window - self.overlap
        self._horizon = max(self._horizon, horizon)
        for key in [key for key in self._delivered if key[0] < horizon]:
            del self._delivered[key]
