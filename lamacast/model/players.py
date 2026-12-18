"""Players: who is on the server, where they stand and how they score."""

from dataclasses import dataclass
from enum import StrEnum


class Side(StrEnum):
    """Which half of the match a player belongs to."""

    ALLIES = "allies"
    AXIS = "axis"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class Position:
    """World coordinates in centimetres."""

    x: int
    y: int
    z: int


@dataclass(frozen=True, slots=True)
class Score:
    """The four score columns of the scoreboard."""

    combat: int = 0
    offense: int = 0
    defense: int = 0
    support: int = 0


@dataclass(frozen=True, slots=True)
class Player:
    """One player at one moment; `position` is None while they are not on the map."""

    id: str
    name: str
    side: Side
    faction: str = ""
    clan_tag: str = ""
    unit: str = ""
    role: str = ""
    loadout: str = ""
    level: int = 0
    kills: int = 0
    deaths: int = 0
    team_kills: int = 0
    vehicles_destroyed: int = 0
    score: Score = Score()
    position: Position | None = None


@dataclass(frozen=True, slots=True)
class PlayerRef:
    """A player as the server log names them: the log has no position or score."""

    id: str
    name: str
    side: Side = Side.NONE
