"""Which of the three points of a row is in play, guessed by playing out the capture of each.

The server lists every point a row may have, not the one chosen for the match. A capture takes some
time of being stronger on the point, so a `Gauge` runs on every point of a contested row. When
the row changes hands, the gauge of the active point must have just filled up; a gauge that fills
while the row stays put is not on the active point. The point that is off by the fewest seconds is
the one. The choice lasts the whole match: an `ActiveTimeline` gives it from the first second.
This mirrors `web/src/analysis/active.ts`.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from math import inf

from lamacast.analysis.capture import ROWS, CaptureState, capture_state
from lamacast.analysis.overview import locate
from lamacast.analysis.zones import capture_lead
from lamacast.catalog import Catalog, Layer, load_catalog
from lamacast.model import Frame, GameMode, Session, Side

CAPTURE = 120  # seconds to take a point in Warfare
# In Offensive only the zone counts. One player alone needs a minute there; whether more
# players are faster is not known.
OFFENSIVE_CAPTURE = 60
DOUBT = 60  # the most seconds one fight can count against a point
MARGIN = 20  # the best point is ahead of the others by this many seconds
MAX_STEP = 2  # a gap in the recording does not move the gauges

ActivePoints = tuple[str | None, ...]
"""Id of the active point of each row in coordinate order, None where it is not known."""

UNKNOWN: ActivePoints = (None,) * ROWS


@dataclass(frozen=True, slots=True)
class ActiveTimeline:
    """The active points of every match in a recording, with the time each match starts."""

    matches: tuple[tuple[int, ActivePoints], ...]

    def at(self, t: int) -> ActivePoints:
        started = [points for start, points in self.matches if start <= t]
        return started[-1] if started else UNKNOWN


def build_active_timeline(
    frames: Iterable[Frame], catalog: Catalog | None = None
) -> ActiveTimeline:
    tracker = ActiveTracker(catalog)
    for frame in frames:
        tracker.feed(frame)
    return tracker.timeline()


@dataclass(slots=True)
class Gauge:
    """The capture of one point: the stronger side fills it, the other drains it as fast."""

    owner: Side
    length: float = CAPTURE
    side: Side = Side.NONE
    seconds: float = 0
    excess: float = 0  # how long it stayed full without the row changing hands

    def feed(self, lead: int, step: float) -> None:
        """Move by `step` seconds; `lead` is the allies' strength minus the axis'."""
        if lead == 0:
            return
        stronger = Side.ALLIES if lead > 0 else Side.AXIS
        if self.seconds == 0:
            self.side = stronger
        if self.side is self.owner:
            return
        if stronger is self.side:
            self.seconds = min(self.seconds + step, self.length + DOUBT)
        else:
            self.seconds = max(self.seconds - step, 0)
        self.excess = max(self.excess, self.seconds - self.length)

    def error(self, taker: Side = Side.NONE) -> float:
        """Seconds this point is off, given who took the row, if anyone did."""
        if taker is Side.NONE:
            return self.excess
        filled = self.seconds if self.side is taker else 0
        return min(max(self.excess, abs(self.length - filled)), DOUBT)


@dataclass(slots=True)
class _Match:
    start: int
    errors: list[dict[str, float]] = field(default_factory=lambda: [{} for _ in range(ROWS)])

    def points(self, gauges: dict[int, dict[str, Gauge]]) -> ActivePoints:
        return tuple(
            _closest(_added(errors, gauges.get(row))) for row, errors in enumerate(self.errors)
        )


class ActiveTracker:
    """Collects active points from frames fed in time order; read them with `timeline()`."""

    def __init__(self, catalog: Catalog | None = None) -> None:
        self._catalog = catalog or load_catalog()
        self._matches: list[_Match] = []
        self._previous: Frame | None = None
        self._gauges: dict[int, dict[str, Gauge]] = {}

    def feed(self, frame: Frame) -> None:
        previous, self._previous = self._previous, frame
        place = locate(frame.session, self._catalog)
        if previous is None or _restarted(previous, frame, place[0] if place else None):
            self._settle_all()
            self._matches.append(_Match(frame.t))
            previous = None
        if place is None or place[0].mode not in (GameMode.WARFARE, GameMode.OFFENSIVE):
            return
        layer, game_map = place
        state = capture_state(layer, game_map, frame.session)
        if previous is not None:
            self._follow(capture_state(layer, game_map, previous.session), state)
        step = min((frame.t - previous.t) / 1000, MAX_STEP) if previous else 0
        warfare = layer.mode is GameMode.WARFARE
        length = CAPTURE if warfare else OFFENSIVE_CAPTURE
        for row in state.contested:
            points = layer.layout.sectors[row]
            gauges = self._gauges.setdefault(
                row, {point.id: Gauge(state.owners[row], length) for point in points}
            )
            for point in points:
                lead = capture_lead(point, frame.players, squares=warfare)
                gauges[point.id].feed(lead, step)

    def timeline(self) -> ActiveTimeline:
        """What is known so far, the fights still going on included."""
        last = self._matches[-1] if self._matches else None
        return ActiveTimeline(
            tuple(
                (match.start, match.points(self._gauges if match is last else {}))
                for match in self._matches
            )
        )

    def _follow(self, before: CaptureState, after: CaptureState) -> None:
        """Close the fights that ended between two frames."""
        changed = [row for row in range(ROWS) if before.owners[row] is not after.owners[row]]
        if len(changed) > 1:  # a gap in the recording: nobody saw how the rows were taken
            self._gauges.clear()
        for row in list(self._gauges):
            if row in changed:
                self._settle(row, after.owners[row])
            elif row not in after.contested:
                self._settle(row)

    def _settle(self, row: int, taker: Side = Side.NONE) -> None:
        match = self._matches[-1]
        match.errors[row] = _added(match.errors[row], self._gauges.pop(row), taker)

    def _settle_all(self) -> None:
        for row in list(self._gauges):
            self._settle(row)


def _added(
    errors: dict[str, float], gauges: dict[str, Gauge] | None, taker: Side = Side.NONE
) -> dict[str, float]:
    if gauges is None:
        return errors
    return {point: errors.get(point, 0) + gauge.error(taker) for point, gauge in gauges.items()}


def _closest(errors: dict[str, float]) -> str | None:
    """The point with the smallest error, if the others are clearly further off."""
    if not errors:
        return None
    best = min(errors, key=lambda point: errors[point])
    second = min((error for point, error in errors.items() if point != best), default=inf)
    return best if second - errors[best] >= MARGIN else None


def _restarted(before: Frame, after: Frame, layer: Layer | None) -> bool:
    """Another map, a clock set back, or a score that only a new match can bring."""
    if after.t < before.t or before.session.map_name != after.session.map_name:
        return True
    if layer is None:
        return False
    return _progress(layer, after.session) < _progress(layer, before.session)


def _progress(layer: Layer, session: Session) -> int:
    """A number that never falls during a match: rows held by anyone, or taken by the attacker."""
    if layer.mode is GameMode.OFFENSIVE:
        return session.allied_score if layer.attacker is Side.ALLIES else session.axis_score
    return session.allied_score + session.axis_score
