"""The match as a whole: server, map, mode, score and morale."""

from dataclasses import dataclass
from enum import StrEnum


class GameMode(StrEnum):
    """Game modes the server can run."""

    WARFARE = "warfare"
    OFFENSIVE = "offensive"
    SKIRMISH = "skirmish"
    CONQUEST = "conquest"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Morale:
    """Conquest counts morale instead of score; it starts at `initial` for both sides."""

    initial: int
    allies: int
    axis: int


@dataclass(frozen=True, slots=True)
class Session:
    """Match state from the server's session info. Times are in seconds."""

    server_name: str
    map_name: str
    mode: GameMode
    allied_faction: str = ""
    axis_faction: str = ""
    allied_score: int = 0
    axis_score: int = 0
    morale: Morale | None = None
    match_time: int = 0
    remaining_time: int = 0
    allied_players: int = 0
    axis_players: int = 0
    max_players: int = 0
    queue: int = 0
    max_queue: int = 0
