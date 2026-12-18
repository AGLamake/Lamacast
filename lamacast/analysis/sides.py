"""Which side of the map each team starts on."""

import statistics
from collections.abc import Iterable, Sequence

from lamacast.catalog import GameMap
from lamacast.model import Player, Side

# Rows are numbered by growing coordinate (x on horizontal maps, y on vertical ones), so
# "allies at the low end" means they start at row 0 and the axis at row 4.
LOW_END_DIRECTIONS = ("left to right", "top to bottom")


def is_vertical(game_map: GameMap) -> bool:
    return game_map.orientation == "vertical"


def allies_at_low_end(game_map: GameMap) -> bool:
    """True when the allies start at the low-coordinate end of the map (row 0)."""
    return game_map.allies_direction in LOW_END_DIRECTIONS


def side_at_low_end(game_map: GameMap) -> Side:
    return Side.ALLIES if allies_at_low_end(game_map) else Side.AXIS


def detect_low_end_side(players: Iterable[Player], vertical: bool) -> Side | None:
    """Guess the side holding the low end from where its players stand; None if one side is absent.

    The catalog knows this from the map, so this is a cross-check for layers it may get wrong.
    """
    allies: list[int] = []
    axis: list[int] = []
    for player in players:
        if player.position is None:
            continue
        coordinate = player.position.y if vertical else player.position.x
        if player.side is Side.ALLIES:
            allies.append(coordinate)
        elif player.side is Side.AXIS:
            axis.append(coordinate)
    if not allies or not axis:
        return None
    return Side.ALLIES if statistics.mean(allies) < statistics.mean(axis) else Side.AXIS


def consensus_low_end(votes: Sequence[Side | None]) -> Side | None:
    """Settle on one side from recent detections, ignoring a few stray ones.

    With fewer than five votes the majority wins; from five on they must all agree, and from
    fifteen on 80% is enough. None means "undecided, keep what you had".
    """
    cast = [vote for vote in votes if vote in (Side.ALLIES, Side.AXIS)]
    if not cast:
        return None
    share = cast.count(Side.ALLIES) / len(cast)
    if len(cast) < 5:
        return Side.ALLIES if share > 0.5 else Side.AXIS if share < 0.5 else None
    threshold = 0.8 if len(cast) >= 15 else 1.0
    if share >= threshold:
        return Side.ALLIES
    if 1 - share >= threshold:
        return Side.AXIS
    return None
