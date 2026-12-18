"""Things that happen during a match: kills, chat, joins, squads, score, match start and end."""

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar

from lamacast.model.players import PlayerRef, Score, Side
from lamacast.model.session import GameMode


class ChatChannel(StrEnum):
    TEAM = "team"
    UNIT = "unit"


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """Base of all events: `t` is ms on the recording clock, `at` is the server's Unix ms."""

    type: ClassVar[str]
    t: int
    at: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Kill(Event):
    type: ClassVar[str] = "kill"
    killer: PlayerRef
    victim: PlayerRef
    weapon: str
    team_kill: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Chat(Event):
    type: ClassVar[str] = "chat"
    player: PlayerRef
    channel: ChatChannel
    text: str
    unit: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Connect(Event):
    type: ClassVar[str] = "connect"
    player: PlayerRef


@dataclass(frozen=True, slots=True, kw_only=True)
class Disconnect(Event):
    type: ClassVar[str] = "disconnect"
    player: PlayerRef


@dataclass(frozen=True, slots=True, kw_only=True)
class TeamSwitch(Event):
    """The log names the player but gives no id."""

    type: ClassVar[str] = "team_switch"
    name: str
    old: Side
    new: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class AdminCam(Event):
    type: ClassVar[str] = "admin_cam"
    player: PlayerRef
    entered: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Kick(Event):
    """The log names the player but gives no id."""

    type: ClassVar[str] = "kick"
    name: str
    reason: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Ban(Event):
    type: ClassVar[str] = "ban"
    name: str
    reason: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchStart(Event):
    type: ClassVar[str] = "match_start"
    map_name: str
    mode: GameMode


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchEnd(Event):
    type: ClassVar[str] = "match_end"
    map_name: str
    mode: GameMode
    allied_score: int
    axis_score: int


@dataclass(frozen=True, slots=True, kw_only=True)
class RoleChange(Event):
    type: ClassVar[str] = "role_change"
    player: PlayerRef
    old: str
    new: str


@dataclass(frozen=True, slots=True, kw_only=True)
class UnitSwitch(Event):
    """An empty `old` or `new` means no squad."""

    type: ClassVar[str] = "unit_switch"
    player: PlayerRef
    old: str
    new: str


@dataclass(frozen=True, slots=True, kw_only=True)
class UnitCreated(Event):
    type: ClassVar[str] = "unit_created"
    side: Side
    unit: str


@dataclass(frozen=True, slots=True, kw_only=True)
class UnitDisbanded(Event):
    type: ClassVar[str] = "unit_disbanded"
    side: Side
    unit: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LevelUp(Event):
    type: ClassVar[str] = "level_up"
    player: PlayerRef
    old: int
    new: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayerScore(Event):
    """What a player had when they left or the match ended."""

    type: ClassVar[str] = "player_score"
    player: PlayerRef
    score: Score
    kills: int
    deaths: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ObjectiveCaptured(Event):
    type: ClassVar[str] = "objective"
    side: Side
    allied_score: int
    axis_score: int


@dataclass(frozen=True, slots=True, kw_only=True)
class WarmupEnded(Event):
    type: ClassVar[str] = "warmup_end"


@dataclass(frozen=True, slots=True, kw_only=True)
class LogLine(Event):
    """A server log line we do not model, kept as the server wrote it so that none is lost."""

    type: ClassVar[str] = "log"
    text: str


AnyEvent = (
    Kill
    | Chat
    | Connect
    | Disconnect
    | TeamSwitch
    | AdminCam
    | Kick
    | Ban
    | MatchStart
    | MatchEnd
    | RoleChange
    | UnitSwitch
    | UnitCreated
    | UnitDisbanded
    | LevelUp
    | PlayerScore
    | ObjectiveCaptured
    | WarmupEnded
    | LogLine
)

EVENT_TYPES: dict[str, type[Event]] = {
    cls.type: cls
    for cls in (
        Kill,
        Chat,
        Connect,
        Disconnect,
        TeamSwitch,
        AdminCam,
        Kick,
        Ban,
        MatchStart,
        MatchEnd,
        RoleChange,
        UnitSwitch,
        UnitCreated,
        UnitDisbanded,
        LevelUp,
        PlayerScore,
        ObjectiveCaptured,
        WarmupEnded,
        LogLine,
    )
}
