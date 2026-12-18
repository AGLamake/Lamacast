"""Turn raw RCON v2 answers into model objects, one player at a time.

hllrcon rejects the whole player list when one entry has an unknown platform, role or
side, so the answers are read here by hand and a bad entry only costs that entry.
"""

import logging
from typing import Any

from lamacast.catalog import Catalog
from lamacast.model import GameMode, Morale, Player, Position, Score, Session, Side

log = logging.getLogger(__name__)

NO_FACTION = 7  # "no side" as the server numbers it today; ids have shifted before


def parse_session(data: dict[str, Any]) -> Session:
    mode = parse_mode(str(data.get("gameMode", "")))
    morale = None
    if mode is GameMode.CONQUEST:
        morale = Morale(
            initial=int(data.get("initialMorale", 0)),
            allies=int(data.get("alliedMorale", 0)),
            axis=int(data.get("axisMorale", 0)),
        )
    return Session(
        server_name=str(data.get("serverName", "")),
        map_name=str(data.get("mapId") or data.get("mapName", "")),
        mode=mode,
        allied_score=int(data.get("alliedScore", 0)),
        axis_score=int(data.get("axisScore", 0)),
        morale=morale,
        match_time=int(data.get("matchTime", 0)),
        remaining_time=int(data.get("remainingMatchTime", 0)),
        allied_players=int(data.get("alliedPlayerCount", 0)),
        axis_players=int(data.get("axisPlayerCount", 0)),
        max_players=int(data.get("maxPlayerCount", 0)),
        queue=int(data.get("queueCount", 0)),
        max_queue=int(data.get("maxQueueCount", 0)),
    )


def parse_mode(name: str) -> GameMode:
    lowered = name.lower()
    if lowered.endswith("offensive"):  # the server says "USOffensive", "GEROffensive"...
        return GameMode.OFFENSIVE
    try:
        return GameMode(lowered)
    except ValueError:
        return GameMode.UNKNOWN


def parse_players(
    data: dict[str, Any], session: dict[str, Any], catalog: Catalog
) -> tuple[Player, ...]:
    """Skip entries that cannot be read; the sides come from the session's two factions."""
    allied, axis = session.get("alliedFaction"), session.get("axisFaction")
    players = []
    for entry in data.get("players", []):
        try:
            players.append(parse_player(entry, allied, axis, catalog))
        except (AttributeError, KeyError, TypeError, ValueError):
            log.warning("skipped an unreadable player entry")
    return tuple(players)


def parse_player(entry: dict[str, Any], allied: Any, axis: Any, catalog: Catalog) -> Player:
    team = entry.get("team")
    side = Side.NONE
    if team is not None and team != NO_FACTION:
        side = Side.ALLIES if team == allied else Side.AXIS if team == axis else Side.NONE
    faction = catalog.faction(team) if side is not Side.NONE and isinstance(team, int) else None
    role = entry.get("role")
    known_role = catalog.role(role) if isinstance(role, int) else None
    stats = entry.get("stats") or {}
    score = entry.get("scoreData") or {}
    return Player(
        id=str(entry["iD"]),
        name=str(entry["name"]),
        side=side,
        faction=faction.short_name if faction else "",
        clan_tag=str(entry.get("clanTag") or ""),
        unit=str(entry.get("platoon") or ""),
        role=known_role.name if known_role else str(role if role is not None else ""),
        loadout=str(entry.get("loadout") or ""),
        level=int(entry.get("level", 0)),
        kills=int(stats.get("infantryKills", 0)) + int(stats.get("vehicleKills", 0)),
        deaths=int(stats.get("deaths", 0)),
        team_kills=int(stats.get("teamKills", 0)),
        vehicles_destroyed=int(stats.get("vehiclesDestroyed", 0)),
        score=Score(
            # the server spells the first column "cOMBAT"
            combat=int(score.get("cOMBAT", 0)),
            offense=int(score.get("offense", 0)),
            defense=int(score.get("defense", 0)),
            support=int(score.get("support", 0)),
        ),
        position=parse_position(entry.get("worldPosition")),
    )


def parse_position(data: dict[str, Any] | None) -> Position | None:
    """(0, 0, 0) is how the server says the player is not on the map."""
    if not data:
        return None
    x, y, z = (round(float(data.get(axis, 0))) for axis in "xyz")
    if x == y == z == 0:
        return None
    return Position(x, y, z)
