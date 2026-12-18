"""The match as a text log, in the line format of HLL Log Utilities that leagues ask for."""

import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone, tzinfo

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
    LevelUp,
    LogLine,
    MatchEnd,
    MatchStart,
    ObjectiveCaptured,
    PlayerRef,
    PlayerScore,
    RoleChange,
    Side,
    TeamSwitch,
    UnitCreated,
    UnitDisbanded,
    UnitSwitch,
    WarmupEnded,
)
from lamacast.recording.reader import RecordingReader
from lamacast.sources.derive import derive_events

KIND_WIDTH = 20


def side_name(side: Side) -> str:
    return side.value.capitalize()


def who(ref: PlayerRef) -> str:
    return f"{ref.name} ({side_name(ref.side)}/{ref.id})"


def one_line(text: str) -> str:
    """A reason or a log line may span several lines; the log keeps one event to a line."""
    return re.sub(r"\s*[\r\n]+\s*", " ", text)


def unit_name(unit: str) -> str:
    return unit or "None"


def stamp(when: datetime) -> str:
    return f"{when:%H:%M:%S} - {when:%a}, {when:%b} {when.day}"


def describe(event: AnyEvent, ids: dict[str, str]) -> tuple[str, str]:
    """The type column and the text of a line; `ids` finds the id of a player the log names only."""

    def named(name: str) -> str:
        return f"{name} ({ids[name]})" if name in ids else name

    match event:
        case Kill() if event.killer.id == event.victim.id:
            return "SUICIDE", who(event.killer)
        case Kill():
            kind = "TEAM KILL" if event.team_kill else "KILL"
            return kind, f"{who(event.killer)} -> {who(event.victim)} with {event.weapon}"
        case Chat():
            channel = f"CHAT[{side_name(event.player.side)}]"
            if event.channel is ChatChannel.UNIT and event.unit:
                channel += f"[{event.unit}]"
            return channel, f"{event.player.name}: {event.text} ({event.player.id})"
        case Connect():
            return "CONNECTED", f"{event.player.name} ({event.player.id})"
        case Disconnect():
            return "DISCONNECTED", f"{event.player.name} ({event.player.id})"
        case TeamSwitch():
            change = f"{side_name(event.old)} -> {side_name(event.new)}"
            return "TEAM SWITCHED", f"{named(event.name)}: {change}"
        case AdminCam():
            kind, what = (
                ("CAMERA ENTERED", "entered") if event.entered else ("CAMERA EXITED", "exited")
            )
            return kind, f"{who(event.player)} {what} admin cam"
        case Kick():
            return "KICK", f"{event.name} has been kicked. [{one_line(event.reason)}]"
        case Ban():
            return "BAN", f"{event.name} has been banned. [{one_line(event.reason)}]"
        case MatchStart():
            return "MATCH STARTED", f"MATCH START {event.map_name} {event.mode.value.capitalize()}"
        case MatchEnd():
            return "MATCH ENDED", (
                f"MATCH ENDED `{event.map_name}` "
                f"ALLIED ({event.allied_score} - {event.axis_score}) AXIS"
            )
        case RoleChange():
            return "ROLE CHANGED", f"{who(event.player)} changed role: {event.old} -> {event.new}"
        case UnitSwitch():
            change = f"{unit_name(event.old)} -> {unit_name(event.new)}"
            return "UNIT SWITCHED", f"{who(event.player)}: {change}"
        case UnitCreated():
            return "UNIT CREATED", f"Unit {event.unit} created on team {side_name(event.side)}"
        case UnitDisbanded():
            return "UNIT DISBANDED", f"Unit {event.unit} disbanded on team {side_name(event.side)}"
        case LevelUp():
            player = f"{event.player.name} ({event.player.id})"
            return "LEVELUP", f"{player} leveled up: {event.old} -> {event.new}"
        case PlayerScore():
            s = event.score
            columns = f"{s.combat} C, {s.offense} O, {s.defense} D, {s.support} S"
            player = f"{event.player.name} ({event.player.id})"
            return "PLAYER SCORE", f"{player}: {columns} (KD: {event.kills}/{event.deaths})"
        case ObjectiveCaptured():
            score = f"ALLIED ({event.allied_score} - {event.axis_score}) AXIS"
            return "OBJECTIVE CAPTURED", f"{side_name(event.side)} captured an objective: {score}"
        case WarmupEnded():
            return "WARMUP ENDED", "WARMUP ENDED"
        case LogLine():
            return "LOG", one_line(event.text)
    raise TypeError(f"no text form for {type(event).__name__}")


def render_line(event: AnyEvent, when: datetime, ids: dict[str, str] | None = None) -> str:
    kind, text = describe(event, ids or {})
    return f"{stamp(when)}\t{kind.ljust(KIND_WIDTH)}\t{text}"


def when_of(event: AnyEvent, started: int, tz: tzinfo) -> datetime:
    """Wall time of an event: the server's own clock when it gave one, else start plus `t`."""
    millis = event.at if event.at is not None else started + event.t
    return datetime.fromtimestamp(millis / 1000, tz)


def timezone_of(hours: float) -> tzinfo:
    return UTC if hours == 0 else timezone(timedelta(hours=hours))


def _ids(reader: RecordingReader, events: list[AnyEvent]) -> dict[str, str]:
    """Names to ids for the log lines that carry a name only; read from who else appears."""
    needed = {e.name for e in events if isinstance(e, TeamSwitch | Kick | Ban)}
    if not needed:
        return {}
    found: dict[str, str] = {}
    for frame in reader.frames():
        found |= {p.name: p.id for p in frame.players if p.name in needed}
        if needed <= found.keys():
            break
    return found


DERIVED = (
    RoleChange,
    UnitSwitch,
    UnitCreated,
    UnitDisbanded,
    LevelUp,
    PlayerScore,
    ObjectiveCaptured,
)


def with_derived(reader: RecordingReader) -> list[AnyEvent]:
    """The events of a recording; one made before they were stored gets them from its frames."""
    events = reader.events()
    if any(isinstance(event, DERIVED) for event in events):
        return events
    previous = None
    found: list[AnyEvent] = []
    for frame in reader.frames():
        found += derive_events(previous, frame)
        previous = frame
    return sorted([*events, *found], key=lambda event: event.t)


def render_log(reader: RecordingReader, tz: tzinfo = UTC) -> Iterator[str]:
    """Every line of the recording's log, oldest first, led by a line saying where it came from."""
    started = int(reader.header["started"])
    # The server's clock is exact to the second; the recording clock only says when we polled.
    events = sorted(with_derived(reader), key=lambda e: e.at if e.at is not None else started + e.t)
    ids = _ids(reader, events)
    yield "-- Exported from a Lamacast recording"
    for event in events:
        yield render_line(event, when_of(event, started, tz), ids)
