"""Turn CRCON API answers into the same model objects the RCON source makes.

CRCON reads the game over RCON too, but renames and reshapes what it reads: squads and roles
come in lower case, the commander's squad is "command", kills leave out vehicle kills. These
are put back here, so a match looks the same whichever way it was read.
"""

import logging
import re
from typing import Any

from lamacast.catalog import Catalog
from lamacast.model import GameMode, Morale, Player, Score, Session, Side
from lamacast.sources.rcon_parse import parse_position

log = logging.getLogger(__name__)

NO_UNIT = {"command", "unassigned"}  # CRCON's names; the game leaves the squad empty
VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")

# Every permission the source needs, and the one endpoint that needs it.
PERMISSIONS = {
    "can_view_detailed_players": "get_detailed_players",
    "can_view_gamestate": "get_gamestate",
    "can_view_recent_logs": "get_recent_logs",
}


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = VERSION.match(text.strip())
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def missing_permissions(result: dict[str, Any]) -> list[str]:
    """Permissions the token lacks; a superuser has them all."""
    if result.get("is_superuser"):
        return []
    held = {p.get("permission") for p in result.get("permissions", []) if isinstance(p, dict)}
    return [name for name in PERMISSIONS if name not in held]


def can_do_more(result: dict[str, Any]) -> bool:
    """The token may change things on the server, not only look."""
    if result.get("is_superuser"):
        return True
    names = (p.get("permission", "") for p in result.get("permissions", []) if isinstance(p, dict))
    return any(not str(name).startswith("can_view_") for name in names)


def parse_gamestate(data: dict[str, Any]) -> Session:
    layer = data.get("current_map") or {}
    mode = parse_mode(data.get("game_mode"))
    morale = None
    if mode is GameMode.CONQUEST:
        morale = Morale(
            initial=int(data.get("initial_morale") or 0),
            allies=int(data.get("allied_morale") or 0),
            axis=int(data.get("axis_morale") or 0),
        )
    return Session(
        server_name=str(data.get("server_name", "")),
        map_name=str(layer.get("id", "") if isinstance(layer, dict) else layer),
        mode=mode,
        allied_score=int(data.get("allied_score", 0)),
        axis_score=int(data.get("axis_score", 0)),
        morale=morale,
        match_time=int(data.get("match_time") or 0),
        remaining_time=round(float(data.get("time_remaining") or 0)),
        allied_players=int(data.get("num_allied_players", 0)),
        axis_players=int(data.get("num_axis_players", 0)),
        queue=int(data.get("queue_count") or 0),
        max_queue=int(data.get("max_queue_count") or 0),
    )


def parse_mode(value: Any) -> GameMode:
    try:
        return GameMode(str(value).lower())
    except ValueError:
        return GameMode.UNKNOWN


def parse_players(data: dict[str, Any], catalog: Catalog) -> tuple[Player, ...]:
    """Skip entries that cannot be read, as the RCON source does."""
    entries = data.get("players") or {}
    players = []
    for entry in entries.values() if isinstance(entries, dict) else entries:
        try:
            players.append(parse_player(entry, catalog))
        except (AttributeError, KeyError, TypeError, ValueError):
            log.warning("skipped an unreadable player entry")
    return tuple(players)


def parse_player(entry: dict[str, Any], catalog: Catalog) -> Player:
    team = entry.get("team")
    side = Side.ALLIES if team == "allies" else Side.AXIS if team == "axis" else Side.NONE
    faction = catalog.faction(str(entry.get("faction") or ""))
    role = str(entry.get("role") or "")
    known_role = catalog.role(role)
    unit = str(entry.get("unit_name") or "")
    return Player(
        id=str(entry["player_id"]),
        name=str(entry["name"]),
        side=side,
        faction=faction.short_name if faction and side is not Side.NONE else "",
        clan_tag=str(entry.get("clan_tag") or ""),
        unit="" if unit in NO_UNIT else unit.upper(),
        role=known_role.name if known_role else role,
        # CRCON lowers the case and the original cannot be told; the game capitalises words.
        loadout=str(entry.get("loadout") or "").title(),
        level=int(entry.get("level", 0)),
        kills=int(entry.get("kills", 0)) + int(entry.get("vehicle_kills") or 0),
        deaths=int(entry.get("deaths", 0)),
        team_kills=int(entry.get("team_kills") or 0),
        vehicles_destroyed=int(entry.get("vehicles_destroyed") or 0),
        score=Score(
            combat=int(entry.get("combat", 0)),
            offense=int(entry.get("offense", 0)),
            defense=int(entry.get("defense", 0)),
            support=int(entry.get("support", 0)),
        ),
        # A player CRCON failed to read comes with (0, 0, 0), which already means off the map.
        position=parse_position(entry.get("world_position")),
    )
