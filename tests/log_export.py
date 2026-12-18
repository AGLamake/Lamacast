"""Reads a line of the HLL Log Utilities export back into an event, to check our own text log."""

import re
from datetime import datetime

from lamacast.model import (
    AdminCam,
    AnyEvent,
    Chat,
    ChatChannel,
    Connect,
    Disconnect,
    GameMode,
    Kill,
    LevelUp,
    MatchEnd,
    MatchStart,
    ObjectiveCaptured,
    PlayerRef,
    PlayerScore,
    RoleChange,
    Score,
    Side,
    TeamSwitch,
    UnitCreated,
    UnitDisbanded,
    UnitSwitch,
    WarmupEnded,
)

SIDES = {"Allies": Side.ALLIES, "Axis": Side.AXIS, "None": Side.NONE}
REF = r"(?P<name>.+?) \((?P<side>Allies|Axis)/(?P<id>\w+)\)"
PLAIN = r"(?P<name>.+?) \((?P<id>\w+)\)"


def ref(match: re.Match[str]) -> PlayerRef:
    return PlayerRef(match["id"], match["name"], SIDES[match["side"]])


def unit(value: str) -> str:
    return "" if value == "None" else value


def parse_line(line: str) -> tuple[datetime, AnyEvent, dict[str, str]]:
    """Wall time, event and the names that the line shows with an id."""
    clock, kind, text = line.rstrip("\n").split("\t")
    when = datetime.strptime(f"2026 {clock}", "%Y %H:%M:%S - %a, %b %d")
    event, ids = _event(kind.strip(), text)
    return when, event, ids


def _event(kind: str, text: str) -> tuple[AnyEvent, dict[str, str]]:
    t = 0
    if kind in ("KILL", "TEAM KILL"):
        m = re.fullmatch(
            rf"{REF} -> (?P<n2>.+?) \((?P<s2>Allies|Axis)/(?P<i2>\w+)\) with (?P<w>.+)", text
        )
        assert m, text
        victim = PlayerRef(m["i2"], m["n2"], SIDES[m["s2"]])
        return Kill(
            t=t, killer=ref(m), victim=victim, weapon=m["w"], team_kill=kind == "TEAM KILL"
        ), {}
    if kind == "SUICIDE":
        m = re.fullmatch(REF, text)
        assert m, text
        return Kill(t=t, killer=ref(m), victim=ref(m), weapon=""), {}
    if kind.startswith("CHAT["):
        m = re.fullmatch(r"CHAT\[(?P<side>\w+)\](?:\[(?P<unit>.+)\])?", kind)
        c = re.fullmatch(r"(?P<name>.+?): (?P<text>.*) \((?P<id>\w+)\)", text)
        assert m, text
        assert c, text
        player = PlayerRef(c["id"], c["name"], SIDES[m["side"]])
        channel = ChatChannel.UNIT if m["unit"] else ChatChannel.TEAM
        return Chat(t=t, player=player, channel=channel, text=c["text"], unit=m["unit"] or ""), {}
    if kind in ("CONNECTED", "DISCONNECTED"):
        m = re.fullmatch(PLAIN, text)
        assert m, text
        player = PlayerRef(m["id"], m["name"])
        return (Connect if kind == "CONNECTED" else Disconnect)(t=t, player=player), {}
    if kind == "TEAM SWITCHED":
        m = re.fullmatch(rf"{PLAIN}: (?P<old>\w+) -> (?P<new>\w+)", text)
        assert m, text
        event = TeamSwitch(t=t, name=m["name"], old=SIDES[m["old"]], new=SIDES[m["new"]])
        return event, {m["name"]: m["id"]}
    if kind in ("CAMERA ENTERED", "CAMERA EXITED"):
        m = re.fullmatch(rf"{REF} (?:entered|exited) admin cam", text)
        assert m, text
        return AdminCam(t=t, player=ref(m), entered=kind == "CAMERA ENTERED"), {}
    if kind == "ROLE CHANGED":
        m = re.fullmatch(rf"{REF} changed role: (?P<old>\w+) -> (?P<new>\w+)", text)
        assert m, text
        return RoleChange(t=t, player=ref(m), old=m["old"], new=m["new"]), {}
    if kind == "UNIT SWITCHED":
        m = re.fullmatch(rf"{REF}: (?P<old>\w+) -> (?P<new>\w+)", text)
        assert m, text
        return UnitSwitch(t=t, player=ref(m), old=unit(m["old"]), new=unit(m["new"])), {}
    if kind in ("UNIT CREATED", "UNIT DISBANDED"):
        m = re.fullmatch(r"Unit (?P<unit>\w+) (?:created|disbanded) on team (?P<side>\w+)", text)
        assert m, text
        cls = UnitCreated if kind == "UNIT CREATED" else UnitDisbanded
        return cls(t=t, side=SIDES[m["side"]], unit=m["unit"]), {}
    if kind == "LEVELUP":
        m = re.fullmatch(rf"{PLAIN} leveled up: (?P<old>\d+) -> (?P<new>\d+)", text)
        assert m, text
        player = PlayerRef(m["id"], m["name"])
        return LevelUp(t=t, player=player, old=int(m["old"]), new=int(m["new"])), {}
    if kind == "PLAYER SCORE":
        pattern = (
            rf"{PLAIN}: (?P<c>\d+) C, (?P<o>\d+) O, (?P<d>\d+) D, (?P<s>\d+) S "
            r"\(KD: (?P<k>\d+)/(?P<deaths>\d+)\)"
        )
        m = re.fullmatch(pattern, text)
        assert m, text
        score = Score(int(m["c"]), int(m["o"]), int(m["d"]), int(m["s"]))
        player = PlayerRef(m["id"], m["name"])
        return PlayerScore(
            t=t, player=player, score=score, kills=int(m["k"]), deaths=int(m["deaths"])
        ), {}
    if kind == "OBJECTIVE CAPTURED":
        m = re.fullmatch(
            r"(?P<side>\w+) captured an objective: ALLIED \((?P<a>\d+) - (?P<x>\d+)\) AXIS", text
        )
        assert m, text
        return (
            ObjectiveCaptured(
                t=t, side=SIDES[m["side"]], allied_score=int(m["a"]), axis_score=int(m["x"])
            ),
            {},
        )
    if kind == "WARMUP ENDED":
        return WarmupEnded(t=t), {}
    if kind == "MATCH STARTED":
        m = re.fullmatch(r"MATCH START (?P<map>.+) (?P<mode>\w+)", text)
        assert m, text
        return MatchStart(t=t, map_name=m["map"], mode=GameMode(m["mode"].lower())), {}
    if kind == "MATCH ENDED":
        m = re.fullmatch(r"MATCH ENDED `(?P<map>.+)` ALLIED \((?P<a>\d+) - (?P<x>\d+)\) AXIS", text)
        assert m, text
        end = MatchEnd(
            t=t,
            map_name=m["map"],
            mode=GameMode.WARFARE,
            allied_score=int(m["a"]),
            axis_score=int(m["x"]),
        )
        return end, {}
    raise AssertionError(f"unknown line type {kind!r}")
