"""Which of the three points of a row is in play, guessed from who stood on them at a capture.

The server lists every point a row may have, not the one chosen for the match. A capture takes about
two minutes of being stronger on the active point, so when a row changes hands, every point of it
scores the new owner's lead in strength summed over that time. The scores of all captures of the row
add up, and the best point is the active one. The choice lasts the whole match: an
`ActiveTimeline` gives it from the first second. This mirrors `web/src/analysis/active.ts`.
"""

from collections import defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass, field

from lamacast.analysis.capture import ROWS, candidate_points, capture_state
from lamacast.analysis.overview import locate
from lamacast.analysis.zones import capture_lead
from lamacast.catalog import Catalog, Layer, load_catalog
from lamacast.model import Frame, GameMode, Session, Side

WINDOW = 120_000  # ms, how long a capture takes
MARGIN = 90  # the best point wins by this much: one player in the zone for half a minute
MAX_STEP = 2  # a gap in the recording does not count as a lead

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
class _Match:
    start: int
    scores: list[dict[str, float]] = field(
        default_factory=lambda: [defaultdict(float) for _ in range(ROWS)]
    )

    def points(self) -> ActivePoints:
        return tuple(_winner(scores) for scores in self.scores)


@dataclass(frozen=True, slots=True)
class _Moment:
    """The allies' lead on each contested point, times the seconds it lasted."""

    t: int
    leads: dict[str, float]


class ActiveTracker:
    """Collects active points from frames fed in time order; read them with `timeline()`."""

    def __init__(self, catalog: Catalog | None = None) -> None:
        self._catalog = catalog or load_catalog()
        self._matches: list[_Match] = []
        self._previous: Frame | None = None
        self._recent: deque[_Moment] = deque()

    def feed(self, frame: Frame) -> None:
        previous, self._previous = self._previous, frame
        place = locate(frame.session, self._catalog)
        if previous is None or _restarted(previous, frame, place[0] if place else None):
            self._matches.append(_Match(frame.t))
            self._recent.clear()
            previous = None
        if place is None or place[0].mode not in (GameMode.WARFARE, GameMode.OFFENSIVE):
            return
        layer, game_map = place
        state = capture_state(layer, game_map, frame.session)
        if previous is not None:
            before = capture_state(layer, game_map, previous.session).owners
            changed = [row for row in range(ROWS) if before[row] is not state.owners[row]]
            if len(changed) == 1:
                self._capture(layer, changed[0], state.owners[changed[0]], frame.t)
            if changed:
                self._recent.clear()  # the next capture starts from nothing
        step = min((frame.t - previous.t) / 1000, MAX_STEP) if previous else 0
        leads = {
            point.id: capture_lead(point, frame.players) * step
            for point in candidate_points(layer, state)
        }
        self._recent.append(_Moment(frame.t, leads))
        while self._recent[0].t < frame.t - WINDOW:
            self._recent.popleft()

    def timeline(self) -> ActiveTimeline:
        return ActiveTimeline(tuple((match.start, match.points()) for match in self._matches))

    def _capture(self, layer: Layer, row: int, side: Side, t: int) -> None:
        if side is Side.NONE:
            return
        sign = 1 if side is Side.ALLIES else -1
        scores = self._matches[-1].scores[row]
        for point in layer.layout.sectors[row]:
            scores[point.id] += sign * sum(
                moment.leads.get(point.id, 0) for moment in self._recent if moment.t >= t - WINDOW
            )


def _winner(scores: dict[str, float]) -> str | None:
    """The point clearly ahead of the others and of zero, if there is one."""
    if not scores:
        return None
    best = max(scores, key=lambda point: scores[point])
    runner_up = max((score for point, score in scores.items() if point != best), default=0)
    return best if scores[best] - max(0, runner_up) >= MARGIN else None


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
