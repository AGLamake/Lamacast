import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from lamacast.model import (
    AnyEvent,
    Chat,
    ChatChannel,
    Frame,
    GameMode,
    Kill,
    LogLine,
    ObjectiveCaptured,
    Player,
    PlayerRef,
    RoleChange,
    Score,
    Session,
    Side,
    TeamSwitch,
    UnitSwitch,
    event_from_dict,
    event_to_dict,
)
from lamacast.recording import RecordingReader, RecordingWriter
from lamacast.recording.textlog import render_line, render_log
from tests.log_export import parse_line

EXPORT = Path(__file__).parent / "fixtures" / "samples" / "hll_log_export.txt"
LINES = [line for line in EXPORT.read_text(encoding="utf-8").splitlines() if "\t" in line]


def test_the_sample_has_every_line_type_of_the_export() -> None:
    kinds = {line.split("\t")[1].strip().split("[")[0] for line in LINES}
    assert {
        "KILL",
        "TEAM KILL",
        "SUICIDE",
        "CHAT",
        "CONNECTED",
        "DISCONNECTED",
        "TEAM SWITCHED",
        "ROLE CHANGED",
        "UNIT SWITCHED",
        "UNIT CREATED",
        "UNIT DISBANDED",
        "PLAYER SCORE",
        "LEVELUP",
        "OBJECTIVE CAPTURED",
        "WARMUP ENDED",
        "MATCH STARTED",
        "MATCH ENDED",
        "CAMERA ENTERED",
        "CAMERA EXITED",
    } <= kinds


@pytest.mark.parametrize("line", LINES)
def test_a_line_of_the_export_survives_the_model_the_file_and_back(line: str) -> None:
    when, event, ids = parse_line(line)
    stored = event_from_dict(json.loads(json.dumps(event_to_dict(event))))
    assert stored == event
    assert render_line(stored, when, ids) == line


def test_the_log_of_a_recording_has_every_event_in_order(tmp_path: Path) -> None:
    path = tmp_path / "match.lcast"
    started = int(datetime(2026, 11, 29, 19, 4, 42, tzinfo=UTC).timestamp() * 1000)
    yato = PlayerRef("1", "Yato", Side.ALLIES)
    neon = PlayerRef("2", "Neon", Side.AXIS)
    events: list[AnyEvent] = [
        Kill(t=1000, killer=yato, victim=neon, weapon="M1 GARAND"),
        RoleChange(t=2000, player=yato, old="Rifleman", new="Medic"),
        UnitSwitch(t=3000, player=yato, old="", new="ABLE"),
        Chat(t=4000, player=yato, channel=ChatChannel.UNIT, text="hi", unit="ABLE"),
        TeamSwitch(t=5000, name="Neon", old=Side.AXIS, new=Side.NONE),
        ObjectiveCaptured(t=6000, side=Side.AXIS, allied_score=2, axis_score=3),
        LogLine(t=7000, text="VOTESYS: Vote [3] completed. Result: X"),
    ]
    frame = Frame.build(
        0,
        Session("S", "foy_warfare", GameMode.WARFARE),
        [Player("2", "Neon", Side.AXIS, score=Score())],
    )
    with RecordingWriter(path, started=started) as writer:
        writer.write_frame(frame)
        for event in events:
            writer.write_event(event)
    lines = list(render_log(RecordingReader(path)))
    assert lines[0].startswith("-- ")
    kinds = [line.split("\t")[1].strip() for line in lines[1:]]
    assert kinds == [
        "KILL",
        "ROLE CHANGED",
        "UNIT SWITCHED",
        "CHAT[Allies][ABLE]",
        "TEAM SWITCHED",
        "OBJECTIVE CAPTURED",
        "LOG",
    ]
    assert lines[1].startswith("19:04:43 - Sun, Nov 29\tKILL")
    assert lines[5].endswith("Neon (2): Axis -> None")
    assert lines[7].endswith("VOTESYS: Vote [3] completed. Result: X")
