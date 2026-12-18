"""Garrisons and outposts, guessed from where players appear after being off the map.

The server does not say where spawn points are. A player who was off the map and is now on it
has just spawned, so the place is a spawn point of their side. Points are collected over the
whole recording into a timeline, and `SpawnTimeline.at(t)` says what stood on the map at any
moment, so seeking in a replay never needs the frames in between to be played.

The rules come from three recorded matches (kharkov, foy, utah beach):

- A point is used by one squad or by several; an outpost belongs to one squad, a garrison is
  used by many. Two squads spawning there within a few minutes make it a garrison.
- Garrisons are reused after pauses of many minutes, so they stay for seven minutes after
  the last spawn, and for as long as the pause between two uses. Outposts last three.
- An enemy standing alone next to a point for a few seconds destroys it. Passing by does not:
  more than a quarter of the long pauses in garrison use have an enemy within 5 m.
- A squad has one outpost, the new one replaces the old.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from lamacast.model import Frame, Player, Side

MERGE_DISTANCE = 3000  # cm, spawns closer than this are one point
CONTACT_DISTANCE = 1000
OUTPOST_CONTACT = 3.0  # seconds a lone enemy must stay close to destroy an outpost
GARRISON_CONTACT = 15.0
MAX_STEP = 2.0  # a gap in the recording does not count as enemy time
OUTPOST_TAIL = 180_000  # ms a point is still shown after its last use
GARRISON_TAIL = 420_000
OUTPOST_BRIDGE = 600_000  # longest silence after which the next spawn is a new point
GARRISON_BRIDGE = 3_600_000
REVIVE_WINDOW = 120_000  # a point "destroyed" and used again this soon was never destroyed


class SpawnKind(StrEnum):
    GARRISON = "garrison"
    OUTPOST = "outpost"


@dataclass(frozen=True, slots=True)
class Spawn:
    """A spawn point as it stands at one moment."""

    x: float
    y: float
    side: Side
    kind: SpawnKind
    last_seen: int
    count: int
    unit: str
    units: frozenset[str]


@dataclass(frozen=True, slots=True)
class SpawnPoint:
    """The life of one spawn point: where, when it was used and how it ended."""

    side: Side
    x: float
    y: float
    garrison: bool
    uses: tuple[tuple[int, str], ...]  # (time in ms, squad of the player), oldest first
    ended: int | None

    def at(self, t: int) -> Spawn | None:
        """The point as of time `t`, or None before its first use and after it is gone."""
        seen = [(when, unit) for when, unit in self.uses if when <= t]
        if not seen or t >= self.gone():
            return None
        units = frozenset(unit for _, unit in seen if unit)
        owner = next((unit for _, unit in self.uses if unit), "")
        kind = SpawnKind.GARRISON if self.garrison else SpawnKind.OUTPOST
        return Spawn(self.x, self.y, self.side, kind, seen[-1][0], len(seen), owner, units)

    def gone(self) -> float:
        """Time from which the point is no longer shown."""
        tail = GARRISON_TAIL if self.garrison else OUTPOST_TAIL
        faded = self.uses[-1][0] + tail
        return faded if self.ended is None else min(faded, self.ended)


@dataclass(frozen=True, slots=True)
class SpawnTimeline:
    """Every spawn point of a recording; the same answers for any order of asking."""

    points: tuple[SpawnPoint, ...]

    def at(self, t: int) -> tuple[Spawn, ...]:
        return tuple(spawn for point in self.points if (spawn := point.at(t)))


def build_spawn_timeline(frames: Iterable[Frame]) -> SpawnTimeline:
    tracker = SpawnTracker()
    for frame in frames:
        tracker.feed(frame)
    return tracker.timeline()


@dataclass(slots=True)
class _Point:
    side: Side
    x: float
    y: float
    garrison: bool = False
    uses: list[tuple[int, str]] = field(default_factory=list)
    last_by_unit: dict[str, int] = field(default_factory=dict)
    contact: float = 0.0
    ended: int | None = None
    destroyed: bool = False

    @property
    def last_use(self) -> int:
        return self.uses[-1][0]

    def silence_limit(self) -> int:
        return GARRISON_BRIDGE if self.garrison else OUTPOST_BRIDGE

    def contact_limit(self) -> float:
        return GARRISON_CONTACT if self.garrison else OUTPOST_CONTACT

    def distance_to(self, player: Player) -> float:
        assert player.position is not None
        return math.hypot(self.x - player.position.x, self.y - player.position.y)

    def use(self, player: Player, t: int) -> None:
        assert player.position is not None
        count = len(self.uses) + 1
        self.x += (player.position.x - self.x) / count
        self.y += (player.position.y - self.y) / count
        if player.unit and any(
            unit != player.unit and t - when <= OUTPOST_TAIL
            for unit, when in self.last_by_unit.items()
        ):
            self.garrison = True
        self.uses.append((t, player.unit))
        if player.unit:
            self.last_by_unit[player.unit] = t

    def freeze(self) -> SpawnPoint:
        return SpawnPoint(self.side, self.x, self.y, self.garrison, tuple(self.uses), self.ended)


class SpawnTracker:
    """Collects spawn points from frames fed in time order; read the result with `timeline()`.

    A change of map, or time going back, ends every point, so one tracker can follow a recording
    across maps.
    """

    def __init__(self) -> None:
        self._points: list[_Point] = []
        self._previous: Frame | None = None

    def feed(self, frame: Frame) -> None:
        previous = self._previous
        self._previous = frame
        if previous is None:
            return
        if frame.t < previous.t:  # the clock restarted: a new recording glued on
            self._end_all(previous.t)
            return
        if previous.session.map_name != frame.session.map_name:
            self._end_all(frame.t)
            return
        before = {player.id: player for player in previous.players}
        # by id, so that the result does not depend on the order the players were listed in
        for player in sorted(frame.players, key=lambda p: p.id):
            was = before.get(player.id)
            if was is not None and was.position is None and is_placed(player):
                self._register(player, frame.t)
        self._check_contact(frame, min((frame.t - previous.t) / 1000, MAX_STEP))

    def timeline(self) -> SpawnTimeline:
        return SpawnTimeline(tuple(point.freeze() for point in self._points if point.uses))

    def _register(self, player: Player, t: int) -> None:
        point = self._join(player, t) or self._revive(player, t) or self._start(player, t)
        point.use(player, t)

    def _join(self, player: Player, t: int) -> _Point | None:
        """The nearest live point of the player's side that this spawn belongs to."""
        near = [
            p
            for p in self._points
            if p.ended is None
            and p.side is player.side
            and p.distance_to(player) <= MERGE_DISTANCE
            and t - p.last_use <= p.silence_limit()
            and not stale_outpost_of_another_squad(p, player, t)
        ]
        return min(near, key=lambda p: p.distance_to(player), default=None)

    def _revive(self, player: Player, t: int) -> _Point | None:
        """A point just judged destroyed that is used again was not destroyed."""
        near = [
            p
            for p in self._points
            if p.destroyed
            and p.ended is not None
            and t - p.ended <= REVIVE_WINDOW
            and p.side is player.side
            and p.distance_to(player) <= MERGE_DISTANCE
        ]
        point = min(near, key=lambda p: p.distance_to(player), default=None)
        if point is not None:
            point.ended, point.destroyed, point.contact = None, False, 0.0
        return point

    def _start(self, player: Player, t: int) -> _Point:
        """A new point; its squad's earlier outpost is gone, a squad has only one."""
        assert player.position is not None
        if player.unit:
            for old in self._points:
                if old.ended is None and old.side is player.side and own_outpost(old, player):
                    old.ended = t
        point = _Point(player.side, player.position.x, player.position.y)
        self._points.append(point)
        return point

    def _check_contact(self, frame: Frame, step: float) -> None:
        grid = player_grid([p for p in frame.players if is_placed(p)])
        for point in self._points:
            if point.ended is not None:
                continue
            if lone_enemy_near(point, grid):
                point.contact += step
                if point.contact >= point.contact_limit():
                    point.ended, point.destroyed = frame.t, True
            else:
                point.contact = 0.0

    def _end_all(self, t: int) -> None:
        for point in self._points:
            if point.ended is None:
                point.ended = t


def is_placed(player: Player) -> bool:
    """On the map and on a side: only these spawn, build and destroy things."""
    return player.position is not None and player.side is not Side.NONE


def own_outpost(point: _Point, player: Player) -> bool:
    return not point.garrison and set(point.last_by_unit) == {player.unit}


def stale_outpost_of_another_squad(point: _Point, player: Player, t: int) -> bool:
    """An outpost unused for a while is gone, so another squad's spawn there starts afresh."""
    if point.garrison or not player.unit or not point.last_by_unit:
        return False
    foreign = player.unit not in point.last_by_unit
    return foreign and t - point.last_use > OUTPOST_TAIL


Grid = dict[tuple[int, int], list[Player]]


def player_grid(players: list[Player]) -> Grid:
    """Players by map cell, so a point only looks at the few around it."""
    grid: Grid = {}
    for player in players:
        assert player.position is not None
        cell = (player.position.x // CONTACT_DISTANCE, player.position.y // CONTACT_DISTANCE)
        grid.setdefault(cell, []).append(player)
    return grid


def lone_enemy_near(point: _Point, grid: Grid) -> bool:
    """An enemy within reach and no friend there to defend the point."""
    column, row = int(point.x // CONTACT_DISTANCE), int(point.y // CONTACT_DISTANCE)
    enemy = False
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for player in grid.get((column + dx, row + dy), ()):
                if point.distance_to(player) > CONTACT_DISTANCE:
                    continue
                if player.side is point.side:
                    return False
                enemy = True
    return enemy
