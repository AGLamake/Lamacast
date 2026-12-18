"""Garrisons and outposts, guessed from where players appear after being off the map.

The server does not say where spawn points are. A player who was off the map and is now on it
has just spawned, so the place is a spawn point of their side. A point used by several squads is
a garrison, one used by a single squad is that squad's outpost. Enemies walking up to a point
destroy it, and unused points fade away.
"""

import math
from dataclasses import dataclass, replace
from enum import StrEnum

from lamacast.model import Frame, Player, Side

SAME_SPAWN_DISTANCE = 3000  # cm, spawns closer than this are one point
OUTPOST_DESTROY_DISTANCE = 1000
GARRISON_DESTROY_DISTANCE = 500
OUTPOST_LIFETIME = 180_000  # ms without a spawn
GARRISON_LIFETIME = 300_000


class SpawnKind(StrEnum):
    GARRISON = "garrison"
    OUTPOST = "outpost"


@dataclass(frozen=True, slots=True)
class Spawn:
    """A spawn point; `x` and `y` average the places where players appeared."""

    x: float
    y: float
    side: Side
    kind: SpawnKind
    last_seen: int
    count: int
    unit: str
    units: frozenset[str]


def track_spawns(
    spawns: tuple[Spawn, ...], previous: Frame | None, current: Frame
) -> tuple[Spawn, ...]:
    """The spawns after `current`; feed it the frames in order and keep what it returns."""
    if previous is not None and previous.session.map_name != current.session.map_name:
        spawns = ()
    before = {} if previous is None else {player.id: player for player in previous.players}
    found = list(spawns)
    for player in current.players:
        if player.position is None or player.side is Side.NONE:
            continue
        was = before.get(player.id)
        if was is not None and was.position is None:
            register_spawn(found, player, current.t)
        found = destroy_near(found, player)
    found = [s for s in found if current.t - s.last_seen < lifetime(s.kind)]
    return tuple(one_outpost_per_squad(found))


def register_spawn(spawns: list[Spawn], player: Player, t: int) -> None:
    """Add the player's spawn place to `spawns` in place, merging it into a close known one."""
    assert player.position is not None
    x, y = player.position.x, player.position.y
    units = frozenset({player.unit}) if player.unit else frozenset()
    for i, spawn in enumerate(spawns):
        if (
            spawn.side is player.side
            and math.hypot(spawn.x - x, spawn.y - y) <= SAME_SPAWN_DISTANCE
        ):
            count = spawn.count + 1
            merged = replace(
                spawn,
                x=(spawn.x * spawn.count + x) / count,
                y=(spawn.y * spawn.count + y) / count,
                last_seen=t,
                count=count,
                units=spawn.units | units,
            )
            spawns[i] = replace(merged, kind=kind_of(merged.units))
            return
    spawns.append(Spawn(x, y, player.side, kind_of(units), t, 1, player.unit, units))


def kind_of(units: frozenset[str]) -> SpawnKind:
    return SpawnKind.GARRISON if len(units) > 1 else SpawnKind.OUTPOST


def destroy_near(spawns: list[Spawn], player: Player) -> list[Spawn]:
    """Drop enemy spawns the player is standing next to."""
    assert player.position is not None
    return [
        s
        for s in spawns
        if s.side is player.side
        or math.hypot(s.x - player.position.x, s.y - player.position.y) > destroy_distance(s.kind)
    ]


def destroy_distance(kind: SpawnKind) -> int:
    return OUTPOST_DESTROY_DISTANCE if kind is SpawnKind.OUTPOST else GARRISON_DESTROY_DISTANCE


def lifetime(kind: SpawnKind) -> int:
    return OUTPOST_LIFETIME if kind is SpawnKind.OUTPOST else GARRISON_LIFETIME


def one_outpost_per_squad(spawns: list[Spawn]) -> list[Spawn]:
    """A squad has one outpost at a time: keep the one it used last."""
    newest: dict[tuple[Side, str], Spawn] = {}
    for spawn in spawns:
        if spawn.kind is SpawnKind.OUTPOST and spawn.unit:
            key = (spawn.side, spawn.unit)
            if key not in newest or spawn.last_seen > newest[key].last_seen:
                newest[key] = spawn
    return [
        s
        for s in spawns
        if s.kind is not SpawnKind.OUTPOST or not s.unit or newest[(s.side, s.unit)] is s
    ]
