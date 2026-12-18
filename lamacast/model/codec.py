"""Plain-dict form of the model, ready for JSON; `*_from_dict` raises ValueError on bad data."""

from collections.abc import Callable
from typing import Any

from lamacast.model.events import (
    EVENT_TYPES,
    AdminCam,
    AnyEvent,
    Ban,
    Chat,
    ChatChannel,
    Connect,
    Disconnect,
    Kick,
    Kill,
    LevelUp,
    LogLine,
    MatchEnd,
    MatchStart,
    ObjectiveCaptured,
    PlayerScore,
    RoleChange,
    TeamSwitch,
    UnitCreated,
    UnitDisbanded,
    UnitSwitch,
    WarmupEnded,
)
from lamacast.model.frame import Frame
from lamacast.model.players import Player, PlayerRef, Position, Score, Side
from lamacast.model.session import GameMode, Morale, Session

type Json = dict[str, Any]


def _side(value: Any) -> Side:
    try:
        return Side(value)
    except ValueError:
        return Side.NONE


def _mode(value: Any) -> GameMode:
    try:
        return GameMode(value)
    except ValueError:
        return GameMode.UNKNOWN


def _malformed[**P, R](load: Callable[P, R]) -> Callable[P, R]:
    """Report a missing or mistyped field as ValueError, whatever its kind."""

    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return load(*args, **kwargs)
        except (KeyError, TypeError) as error:
            raise ValueError(f"malformed {load.__name__}: {error!r}") from error

    wrapper.__name__ = load.__name__
    return wrapper


def position_to_dict(position: Position | None) -> list[int] | None:
    return None if position is None else [position.x, position.y, position.z]


def position_from_dict(data: list[int] | None) -> Position | None:
    if data is None:
        return None
    x, y, z = data
    return Position(int(x), int(y), int(z))


def player_to_dict(player: Player) -> Json:
    return {
        "id": player.id,
        "name": player.name,
        "side": player.side.value,
        "faction": player.faction,
        "clantag": player.clan_tag,
        "unit": player.unit,
        "role": player.role,
        "loadout": player.loadout,
        "level": player.level,
        "kills": player.kills,
        "deaths": player.deaths,
        "team_kills": player.team_kills,
        "vehicles_destroyed": player.vehicles_destroyed,
        "combat_score": player.score.combat,
        "offense_score": player.score.offense,
        "defense_score": player.score.defense,
        "support_score": player.score.support,
        "pos": position_to_dict(player.position),
    }


@_malformed
def player_from_dict(data: Json) -> Player:
    return Player(
        id=str(data["id"]),
        name=str(data["name"]),
        side=_side(data.get("side")),
        faction=str(data.get("faction", "")),
        clan_tag=str(data.get("clantag", "")),
        unit=str(data.get("unit", "")),
        role=str(data.get("role", "")),
        loadout=str(data.get("loadout", "")),
        level=int(data.get("level", 0)),
        kills=int(data.get("kills", 0)),
        deaths=int(data.get("deaths", 0)),
        team_kills=int(data.get("team_kills", 0)),
        vehicles_destroyed=int(data.get("vehicles_destroyed", 0)),
        score=Score(
            combat=int(data.get("combat_score", 0)),
            offense=int(data.get("offense_score", 0)),
            defense=int(data.get("defense_score", 0)),
            support=int(data.get("support_score", 0)),
        ),
        position=position_from_dict(data.get("pos")),
    )


def score_to_dict(score: Score) -> Json:
    return {
        "combat": score.combat,
        "offense": score.offense,
        "defense": score.defense,
        "support": score.support,
    }


@_malformed
def score_from_dict(data: Json) -> Score:
    return Score(
        combat=int(data.get("combat", 0)),
        offense=int(data.get("offense", 0)),
        defense=int(data.get("defense", 0)),
        support=int(data.get("support", 0)),
    )


def ref_to_dict(ref: PlayerRef) -> Json:
    return {"id": ref.id, "name": ref.name, "side": ref.side.value}


@_malformed
def ref_from_dict(data: Json) -> PlayerRef:
    return PlayerRef(id=str(data["id"]), name=str(data["name"]), side=_side(data.get("side")))


def session_to_dict(session: Session) -> Json:
    morale = session.morale
    return {
        "server": session.server_name,
        "map": session.map_name,
        "mode": session.mode.value,
        "allied_faction": session.allied_faction,
        "axis_faction": session.axis_faction,
        "allied_score": session.allied_score,
        "axis_score": session.axis_score,
        "morale": None if morale is None else [morale.initial, morale.allies, morale.axis],
        "match_time": session.match_time,
        "remaining_time": session.remaining_time,
        "allied_players": session.allied_players,
        "axis_players": session.axis_players,
        "max_players": session.max_players,
        "queue": session.queue,
        "max_queue": session.max_queue,
    }


@_malformed
def session_from_dict(data: Json) -> Session:
    morale = data.get("morale")
    return Session(
        server_name=str(data["server"]),
        map_name=str(data["map"]),
        mode=_mode(data.get("mode")),
        allied_faction=str(data.get("allied_faction", "")),
        axis_faction=str(data.get("axis_faction", "")),
        allied_score=int(data.get("allied_score", 0)),
        axis_score=int(data.get("axis_score", 0)),
        morale=None if morale is None else Morale(*(int(v) for v in morale)),
        match_time=int(data.get("match_time", 0)),
        remaining_time=int(data.get("remaining_time", 0)),
        allied_players=int(data.get("allied_players", 0)),
        axis_players=int(data.get("axis_players", 0)),
        max_players=int(data.get("max_players", 0)),
        queue=int(data.get("queue", 0)),
        max_queue=int(data.get("max_queue", 0)),
    )


def frame_to_dict(frame: Frame) -> Json:
    return {
        "t": frame.t,
        "session": session_to_dict(frame.session),
        "players": [player_to_dict(p) for p in frame.players],
    }


@_malformed
def frame_from_dict(data: Json) -> Frame:
    players = (player_from_dict(p) for p in data["players"])
    return Frame.build(int(data["t"]), session_from_dict(data["session"]), players)


def event_to_dict(event: AnyEvent) -> Json:
    data: Json = {"type": event.type, "t": event.t, "at": event.at}
    match event:
        case Kill():
            data |= {
                "by": ref_to_dict(event.killer),
                "to": ref_to_dict(event.victim),
                "weapon": event.weapon,
                "team_kill": event.team_kill,
            }
        case Chat():
            data |= {
                "player": ref_to_dict(event.player),
                "channel": event.channel.value,
                "text": event.text,
                "unit": event.unit,
            }
        case Connect() | Disconnect():
            data["player"] = ref_to_dict(event.player)
        case TeamSwitch():
            data |= {"name": event.name, "old": event.old.value, "new": event.new.value}
        case AdminCam():
            data |= {"player": ref_to_dict(event.player), "entered": event.entered}
        case Kick() | Ban():
            data |= {"name": event.name, "reason": event.reason}
        case MatchStart():
            data |= {"map": event.map_name, "mode": event.mode.value}
        case MatchEnd():
            data |= {
                "map": event.map_name,
                "mode": event.mode.value,
                "allied_score": event.allied_score,
                "axis_score": event.axis_score,
            }
        case RoleChange() | UnitSwitch() | LevelUp():
            data |= {"player": ref_to_dict(event.player), "old": event.old, "new": event.new}
        case UnitCreated() | UnitDisbanded():
            data |= {"side": event.side.value, "unit": event.unit}
        case PlayerScore():
            data |= {
                "player": ref_to_dict(event.player),
                "score": score_to_dict(event.score),
                "kills": event.kills,
                "deaths": event.deaths,
            }
        case ObjectiveCaptured():
            data |= {
                "side": event.side.value,
                "allied_score": event.allied_score,
                "axis_score": event.axis_score,
            }
        case LogLine():
            data["text"] = event.text
    return data


@_malformed
def event_from_dict(data: Json) -> AnyEvent | None:
    """Rebuild an event; returns None for a type this version does not know."""
    kind = data["type"]
    if kind not in EVENT_TYPES:
        return None
    t, at = int(data["t"]), data.get("at")
    match kind:
        case "kill":
            return Kill(
                t=t,
                at=at,
                killer=ref_from_dict(data["by"]),
                victim=ref_from_dict(data["to"]),
                weapon=str(data["weapon"]),
                team_kill=bool(data.get("team_kill", False)),
            )
        case "chat":
            return Chat(
                t=t,
                at=at,
                player=ref_from_dict(data["player"]),
                channel=ChatChannel(data["channel"]),
                text=str(data["text"]),
                unit=str(data.get("unit", "")),
            )
        case "connect":
            return Connect(t=t, at=at, player=ref_from_dict(data["player"]))
        case "disconnect":
            return Disconnect(t=t, at=at, player=ref_from_dict(data["player"]))
        case "team_switch":
            return TeamSwitch(
                t=t,
                at=at,
                name=str(data["name"]),
                old=_side(data.get("old")),
                new=_side(data.get("new")),
            )
        case "admin_cam":
            return AdminCam(
                t=t, at=at, player=ref_from_dict(data["player"]), entered=bool(data["entered"])
            )
        case "kick":
            return Kick(t=t, at=at, name=str(data["name"]), reason=str(data.get("reason", "")))
        case "ban":
            return Ban(t=t, at=at, name=str(data["name"]), reason=str(data.get("reason", "")))
        case "match_start":
            return MatchStart(t=t, at=at, map_name=str(data["map"]), mode=_mode(data.get("mode")))
        case "role_change":
            return RoleChange(
                t=t,
                at=at,
                player=ref_from_dict(data["player"]),
                old=str(data["old"]),
                new=str(data["new"]),
            )
        case "unit_switch":
            return UnitSwitch(
                t=t,
                at=at,
                player=ref_from_dict(data["player"]),
                old=str(data["old"]),
                new=str(data["new"]),
            )
        case "level_up":
            return LevelUp(
                t=t,
                at=at,
                player=ref_from_dict(data["player"]),
                old=int(data["old"]),
                new=int(data["new"]),
            )
        case "unit_created":
            return UnitCreated(t=t, at=at, side=_side(data.get("side")), unit=str(data["unit"]))
        case "unit_disbanded":
            return UnitDisbanded(t=t, at=at, side=_side(data.get("side")), unit=str(data["unit"]))
        case "player_score":
            return PlayerScore(
                t=t,
                at=at,
                player=ref_from_dict(data["player"]),
                score=score_from_dict(data["score"]),
                kills=int(data.get("kills", 0)),
                deaths=int(data.get("deaths", 0)),
            )
        case "objective":
            return ObjectiveCaptured(
                t=t,
                at=at,
                side=_side(data.get("side")),
                allied_score=int(data.get("allied_score", 0)),
                axis_score=int(data.get("axis_score", 0)),
            )
        case "warmup_end":
            return WarmupEnded(t=t, at=at)
        case "log":
            return LogLine(t=t, at=at, text=str(data["text"]))
        case _:
            return MatchEnd(
                t=t,
                at=at,
                map_name=str(data["map"]),
                mode=_mode(data.get("mode")),
                allied_score=int(data.get("allied_score", 0)),
                axis_score=int(data.get("axis_score", 0)),
            )
