"""Smooth positions between two frames, so markers glide instead of jumping once a second."""

from lamacast.model import Frame, Player, Position

# A player who moved further than this between two frames did not walk: they died and respawned.
MAX_WALK = 30_000  # cm


def lerp(a: int, b: int, fraction: float) -> int:
    return round(a + (b - a) * fraction)


def interpolate_position(before: Player, after: Player, fraction: float) -> Position | None:
    """Where a player is `fraction` (0..1) of the way from one frame to the next.

    Someone off the map in either frame has no place in between.
    """
    start, end = before.position, after.position
    if start is None or end is None:
        return None
    if abs(end.x - start.x) > MAX_WALK or abs(end.y - start.y) > MAX_WALK:
        return start
    return Position(
        lerp(start.x, end.x, fraction),
        lerp(start.y, end.y, fraction),
        lerp(start.z, end.z, fraction),
    )


def positions_at(before: Frame, after: Frame, t: int) -> dict[str, Position]:
    """Positions of everyone on the map at time `t` between two frames."""
    span = after.t - before.t
    fraction = min(max((t - before.t) / span, 0.0), 1.0) if span > 0 else 0.0
    found = {}
    for player in before.players:
        later = after.get(player.id)
        if later is not None and (place := interpolate_position(player, later, fraction)):
            found[player.id] = place
    return found
