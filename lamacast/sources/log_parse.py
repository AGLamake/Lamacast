"""Turn one admin log line into a model event; a line we do not model is kept as it is."""

import re
from typing import Any

from hllrcon.admin_logs import (
    HLLAdminLog,
    HLLMatchEndAdminLog,
    HLLMatchStartAdminLog,
    HLLPlayerBanAdminLog,
    HLLPlayerConnectAdminLog,
    HLLPlayerDisconnectAdminLog,
    HLLPlayerEnterAdminCameraAdminLog,
    HLLPlayerKickAdminLog,
    HLLPlayerKillAdminLog,
    HLLPlayerLeaveAdminCameraAdminLog,
    HLLPlayerSendMessageAdminLog,
    HLLPlayerTeamKillAdminLog,
    HLLPlayerTeamSwitchAdminLog,
)

from lamacast.model import (
    AdminCam,
    AnyEvent,
    Ban,
    Chat,
    ChatChannel,
    Connect,
    Disconnect,
    Kick,
    Kill,
    LogLine,
    MatchEnd,
    MatchStart,
    PlayerRef,
    Side,
    TeamSwitch,
)
from lamacast.sources.rcon_parse import parse_mode

# "[449 ms (1711657986)] KILL: ..." — the bracket says how long ago the line was written
# and changes between polls, so it is not part of a line's identity.
LINE = re.compile(r"^\[.+? \((?P<time>\d+)\)\] (?P<body>[\w\W]+)$")


def split_line(message: str) -> tuple[int, str] | None:
    """Server time in seconds and the text after the bracket, or None for a broken line."""
    match = LINE.match(message)
    return (int(match["time"]), match["body"]) if match else None


def parse_event(seconds: int, body: str, t: int) -> AnyEvent | None:
    """The event of a line written at server time `seconds`, placed at `t` ms of the recording."""
    if not body.strip():
        return None
    when: dict[str, Any] = {"t": t, "at": seconds * 1000}
    try:
        log = HLLAdminLog.parse(f"[0 ms ({seconds})] {body}")
    except ValueError:
        return LogLine(**when, text=body)
    match log:
        case HLLPlayerKillAdminLog() | HLLPlayerTeamKillAdminLog():
            return Kill(
                **when,
                killer=PlayerRef(
                    log.instigator_id, log.instigator_name, side(log.instigator_team_name)
                ),
                victim=PlayerRef(log.victim_id, log.victim_name, side(log.victim_team_name)),
                weapon=log.weapon_id,
                team_kill=isinstance(log, HLLPlayerTeamKillAdminLog),
            )
        case HLLPlayerSendMessageAdminLog():
            return Chat(
                **when,
                player=PlayerRef(log.player_id, log.player_name, side(log.player_team_name)),
                channel=ChatChannel(log.channel.lower()),
                text=log.message,
            )
        case HLLPlayerConnectAdminLog():
            return Connect(**when, player=PlayerRef(log.player_id, log.player_name))
        case HLLPlayerDisconnectAdminLog():
            return Disconnect(**when, player=PlayerRef(log.player_id, log.player_name))
        case HLLPlayerEnterAdminCameraAdminLog() | HLLPlayerLeaveAdminCameraAdminLog():
            entered = isinstance(log, HLLPlayerEnterAdminCameraAdminLog)
            return AdminCam(
                **when, player=PlayerRef(log.player_id, log.player_name), entered=entered
            )
        case HLLPlayerTeamSwitchAdminLog():
            return TeamSwitch(
                **when,
                name=log.player_name,
                old=side(log.old_team_name),
                new=side(log.new_team_name),
            )
        case HLLPlayerKickAdminLog():
            return Kick(**when, name=log.player_name, reason=log.reason)
        case HLLPlayerBanAdminLog():
            return Ban(**when, name=log.player_name, reason=log.reason)
        case HLLMatchStartAdminLog():
            return MatchStart(**when, map_name=log.map_name, mode=parse_mode(log.game_mode_id))
        case HLLMatchEndAdminLog():
            return MatchEnd(
                **when,
                map_name=log.map_name,
                mode=parse_mode(log.game_mode_id),
                allied_score=log.allied_score,
                axis_score=log.axis_score,
            )
        case _:
            return LogLine(**when, text=body)  # votes, messages to players, whatever the game adds


def side(name: str) -> Side:
    return {"Allies": Side.ALLIES, "Axis": Side.AXIS}.get(name, Side.NONE)
