"""Who stands on a capture point: zone tests and presence counts, from positions alone."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from lamacast.catalog import Objective
from lamacast.model import Frame, Player, Position, Side

BLOCK = 40_000  # side of the four squares around a point, cm
MAP_EDGE = 100_000  # the grid runs from -1 km to 1 km

IN_ZONE = 3  # what a player adds to a capture from inside the zone
IN_SQUARES = 1  # and from the four squares around it


@dataclass(frozen=True, slots=True)
class Presence:
    """Players of each side inside a zone."""

    allies: int = 0
    axis: int = 0

    @property
    def total(self) -> int:
        return self.allies + self.axis

    def __add__(self, other: "Presence") -> "Presence":
        return Presence(self.allies + other.allies, self.axis + other.axis)


def in_zone(position: Position, point: Objective) -> bool:
    """The hard zone is a sphere around the point."""
    dx, dy, dz = position.x - point.x, position.y - point.y, position.z - point.z
    return dx * dx + dy * dy + dz * dz <= point.radius * point.radius


def presence_at(point: Objective, players: Iterable[Player]) -> Presence:
    """Players on the map with a side who stand in the point's zone."""
    allies = axis = 0
    for player in players:
        if player.position is None or not in_zone(player.position, point):
            continue
        allies += player.side is Side.ALLIES
        axis += player.side is Side.AXIS
    return Presence(allies, axis)


def in_squares(position: Position, point: Objective) -> bool:
    """The four squares of the grid that belong to the point."""
    return _block(position.x) == _block(point.x) and _block(position.y) == _block(point.y)


def capture_lead(point: Objective, players: Iterable[Player], *, squares: bool = True) -> int:
    """How far the allies are ahead in capture strength; below zero the axis are.

    Without `squares` only the players inside the zone count.
    """
    lead = 0
    for player in players:
        if player.position is None or player.side not in (Side.ALLIES, Side.AXIS):
            continue
        if in_zone(player.position, point):
            strength = IN_ZONE
        elif squares and in_squares(player.position, point):
            strength = IN_SQUARES
        else:
            continue
        lead += strength if player.side is Side.ALLIES else -strength
    return lead


def presence_over(points: Sequence[Objective], frames: Iterable[Frame]) -> dict[str, Presence]:
    """Presence at each point summed over frames (player-frames, not distinct players).

    A single frame can miss a capture in progress, so the caller passes a window of frames,
    for example the last 90 seconds before the score changed.
    """
    total = {point.id: Presence() for point in points}
    for frame in frames:
        for point in points:
            total[point.id] += presence_at(point, frame.players)
    return total


def busiest_point(presence: dict[str, Presence]) -> str | None:
    """Id of the point with the most people, or None when nobody is there or two tie."""
    ranked = sorted(presence.items(), key=lambda item: item[1].total, reverse=True)
    if not ranked or ranked[0][1].total == 0:
        return None
    if len(ranked) > 1 and ranked[1][1].total == ranked[0][1].total:
        return None
    return ranked[0][0]


def holder_by_presence(presence: Presence) -> Side:
    """The side with more people on the point; NONE when equal or empty."""
    if presence.allies > presence.axis:
        return Side.ALLIES
    if presence.axis > presence.allies:
        return Side.AXIS
    return Side.NONE


def _block(coordinate: float) -> int:
    return int((coordinate + MAP_EDGE) // BLOCK)
