"""Which rows of the map are being fought over, who holds the others, and where the points are.

All four modes share one picture: five rows from one edge of the map to the other, numbered by
growing coordinate, each with capture points. What differs is how the score maps onto rows:

- Warfare: the score of each side is the number of rows it holds, counted from its own edge.
- Offensive: the same map, but one side attacks and takes rows one by one from its own edge.
  What the server puts in the score here is not confirmed (R11), so the attacker's score is
  taken as the number of rows it has captured.
- Skirmish: one point, nothing moves.
- Conquest: five points, all fought over at once; the score is replaced by morale.
"""

from dataclasses import dataclass

from lamacast.analysis.sides import allies_at_low_end
from lamacast.catalog import GameMap, Layer, Objective
from lamacast.model import GameMode, Session, Side

ROWS = 5


@dataclass(frozen=True, slots=True)
class CaptureState:
    """Rows in contest and the owner of every row, both in coordinate order (row 0 first)."""

    contested: tuple[int, ...]
    owners: tuple[Side, ...]


def capture_state(layer: Layer, game_map: GameMap, session: Session) -> CaptureState:
    """Rows in play and who holds each, from the layer and the session's score."""
    allies_low = allies_at_low_end(game_map)
    match layer.mode:
        case GameMode.WARFARE:
            return warfare_state(session.allied_score, session.axis_score, allies_low)
        case GameMode.OFFENSIVE:
            return offensive_state(layer.attacker, session, allies_low)
        case GameMode.SKIRMISH | GameMode.CONQUEST:
            return fixed_state(layer)
        case _:
            return CaptureState((), (Side.NONE,) * ROWS)


def warfare_state(allied_score: int, axis_score: int, allies_low: bool) -> CaptureState:
    """Scores are rows held: 2:2 means the middle row is up for grabs, 2:3 or 1:4 that two are.

    Counted from the allies' edge, the allies hold rows below `allied_score`, the axis the rows
    from `ROWS - axis_score` up, and the contested ones are the rows between or at the border.
    """
    total = allied_score + axis_score
    if not (0 <= allied_score <= ROWS and 0 <= axis_score <= ROWS and total in (4, 5)):
        return CaptureState((), (Side.NONE,) * ROWS)
    from_allies = [
        Side.ALLIES if i < allied_score else Side.AXIS if i >= ROWS - axis_score else Side.NONE
        for i in range(ROWS)
    ]
    rows = [allied_score] if total == 4 else [allied_score - 1, allied_score]
    if total == ROWS and ROWS in (allied_score, axis_score):
        rows = []  # one side holds every row: the match is decided
    return CaptureState(
        contested=tuple(_in_coordinates(row, allies_low) for row in rows),
        owners=tuple(from_allies if allies_low else reversed(from_allies)),
    )


def offensive_state(attacker: Side | None, session: Session, allies_low: bool) -> CaptureState:
    """The attacker owns the rows it has taken, the defender the rest, and the next one is open."""
    if attacker not in (Side.ALLIES, Side.AXIS):
        return CaptureState((), (Side.NONE,) * ROWS)
    taken = session.allied_score if attacker is Side.ALLIES else session.axis_score
    taken = max(0, min(taken, ROWS))
    defender = Side.AXIS if attacker is Side.ALLIES else Side.ALLIES
    from_attacker = [attacker if i < taken else defender for i in range(ROWS)]
    attacker_low = allies_low == (attacker is Side.ALLIES)
    return CaptureState(
        contested=(_in_coordinates(taken, attacker_low),) if taken < ROWS else (),
        owners=tuple(from_attacker if attacker_low else reversed(from_attacker)),
    )


def fixed_state(layer: Layer) -> CaptureState:
    """Skirmish and Conquest: every row that has a point is in play, the owners are unknown."""
    contested = tuple(row for row, points in enumerate(layer.layout.sectors) if points)
    return CaptureState(contested, (Side.NONE,) * ROWS)


def candidate_points(layer: Layer, state: CaptureState) -> tuple[Objective, ...]:
    """Points that may be the active one: three per contested row in Warfare and Offensive."""
    sectors = layer.layout.sectors
    return tuple(point for row in state.contested for point in sectors[row])


def _in_coordinates(row_from_edge: int, edge_is_low: bool) -> int:
    """Turn a row counted from one edge into a row counted from the low end."""
    return row_from_edge if edge_is_low else ROWS - 1 - row_from_edge
