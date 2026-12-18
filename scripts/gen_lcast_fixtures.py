"""Writes the recordings that the Python and the TypeScript readers are both tested against.

Run it again only when the format changes: tests/fixtures/lcast/ holds the bytes and the
stream every reader must produce from them.
"""

import json
import random
from datetime import UTC
from pathlib import Path

from lamacast.analysis import (
    build_spawn_timeline,
    detect_vehicles,
    side_stats,
    squad_stats,
)
from lamacast.catalog import load_catalog
from lamacast.model import (
    AdminCam,
    Ban,
    Chat,
    ChatChannel,
    Connect,
    Disconnect,
    Frame,
    GameMode,
    Kick,
    Kill,
    LevelUp,
    LogLine,
    MatchEnd,
    MatchStart,
    Morale,
    ObjectiveCaptured,
    Player,
    PlayerRef,
    PlayerScore,
    Position,
    RoleChange,
    Score,
    Session,
    Side,
    TeamSwitch,
    UnitCreated,
    UnitDisbanded,
    UnitSwitch,
    WarmupEnded,
    event_to_dict,
    frame_to_dict,
)
from lamacast.recording import RecordingReader, RecordingWriter
from lamacast.recording.blocks import pack_block
from lamacast.recording.textlog import render_log

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "lcast"
SECOND = 1000
YATO = PlayerRef("76561198000000001", "Йато", Side.ALLIES)
NEON = PlayerRef("76561198000000002", 'Neon "the <b>" one', Side.AXIS)


def warfare_frames(seconds: int = 62, players: int = 6) -> list[Frame]:
    rng = random.Random(7)
    places = [
        [rng.randrange(-5000, 5000) * 10, rng.randrange(-5000, 5000) * 10, 0]
        for _ in range(players)
    ]
    kills = [0] * players
    frames = []
    for second in range(seconds):
        crowd = []
        for i in range(players):
            if i == 3 and 20 <= second < 28:
                continue  # leaves and comes back
            places[i][0] += rng.randrange(-5, 6) * 10
            places[i][1] += rng.randrange(-5, 6) * 10
            kills[i] += rng.random() < 0.05
            dead = rng.random() < 0.08
            crowd.append(
                Player(
                    id=f"7656119800000000{i}",
                    name=f"Игрок {i}" if i % 2 else f"Player {i}",
                    side=Side.ALLIES if i % 2 else Side.AXIS,
                    faction="US" if i % 2 else "Germany",
                    unit="ABLE",
                    role="Rifleman",
                    level=10 + i,
                    kills=kills[i],
                    score=Score(combat=kills[i] * 10, support=second),
                    position=None if dead else Position(*places[i]),
                )
            )
        session = Session(
            "Test server",
            "foy_warfare",
            GameMode.WARFARE,
            allied_score=second // 25,
            axis_score=2,
            match_time=second,
        )
        frames.append(Frame.build(second * SECOND, session, crowd))
    return frames


def conquest_frames() -> list[Frame]:
    walker = Player("a", "A", Side.ALLIES, position=Position(100, 200, 0))
    frames = []
    for second in range(5):
        session = Session(
            "Test server",
            "CAR_L_1944_Conquest_Day",
            GameMode.CONQUEST,
            morale=Morale(100, 100 - second * 3, 100 - second),
            match_time=second,
        )
        frames.append(Frame.build(second * SECOND, session, [walker] if second != 2 else []))
    return frames


def field_frames() -> list[Frame]:
    """A minute at the front: an outpost grows into a garrison and is taken; a tank crew splits."""
    frames = []
    for second in range(62):

        def at(x: int, y: int) -> Position:
            return Position(x, y, 0)

        crowd = [
            Player(
                "a1",
                "Anna",
                Side.ALLIES,
                unit="ABLE",
                role="Rifleman",
                kills=5,
                deaths=2,
                score=Score(combat=120, offense=40, defense=10, support=0),
                position=at(1000, 2000)
                if 5 <= second < 30
                else at(30000, 30000)
                if second >= 30
                else None,
            ),
            Player(
                "b1",
                "Boris",
                Side.ALLIES,
                unit="BAKER",
                role="Medic",
                kills=1,
                deaths=0,
                team_kills=1,
                score=Score(combat=10, offense=0, defense=0, support=75),
                position=at(1500, 2200)
                if 20 <= second < 30
                else at(32000, 30000)
                if second >= 30
                else None,
            ),
            Player(
                "c1",
                "Carl",
                Side.ALLIES,
                unit="CHARLIE",
                role="TankCommander",
                position=at(-20000, 10000)
                if second < 40
                else at(-20000 + (second - 39) * 500, 10000),
            ),
            Player(
                "c2",
                "Cora",
                Side.ALLIES,
                unit="CHARLIE",
                role="Crewman",
                position=at(-20000, 10000)
                if second < 40
                else at(-20000, 10000 + (second - 39) * 500),
            ),
            Player(
                "x1",
                "Xaver",
                Side.AXIS,
                unit="ABLE",
                role="Rifleman",
                kills=3,
                deaths=3,
                score=Score(combat=60, offense=20, defense=30, support=5),
                position=at(50000, -30000)
                if 10 <= second < 35
                else at(1200, 2000)
                if second >= 35
                else None,
            ),
        ]
        session = Session("Test server", "foy_warfare", GameMode.WARFARE, match_time=second)
        frames.append(Frame.build(second * SECOND, session, crowd))
    return frames


def field_analysis(frames: list[Frame]) -> dict:
    """What the analysis finds in the field recording: the shared answer for both languages."""
    timeline = build_spawn_timeline(frames)
    catalog = load_catalog()
    spawns = {
        str(second): sorted(
            [round(s.x), round(s.y), s.side.value, s.kind.value, s.count]
            for s in timeline.at(second * SECOND)
        )
        for second in (4, 6, 21, 29, 45, 52, 61)
    }
    vehicles = {
        str(second): sorted(
            [v.x, v.y, v.kind.value, len(v.crew)]
            for v in detect_vehicles(frames[second].players, catalog)
        )
        for second in (10, 39, 41)
    }
    players = frames[10].players
    stats = {
        "sides": {
            side.value: stats_row(side_stats(players, side)) for side in (Side.ALLIES, Side.AXIS)
        },
        "squads": {
            side.value: {
                unit: stats_row(row) for unit, row in sorted(squad_stats(players, side).items())
            }
            for side in (Side.ALLIES, Side.AXIS)
        },
    }
    return {"spawns": spawns, "vehicles": vehicles, "stats": stats}


def stats_row(row) -> list:
    score = row.score
    return [
        row.size,
        row.kills,
        row.deaths,
        row.team_kills,
        score.combat,
        score.offense,
        score.defense,
        score.support,
        round(row.kd, 4),
    ]


def write(name: str, frames: list[Frame], events: list) -> Path:
    path = OUT / name
    path.unlink(missing_ok=True)
    pending = sorted(events, key=lambda e: e.t)
    with RecordingWriter(path, started=START) as writer:
        for frame in frames:
            writer.write_frame(frame)
            while pending and pending[0].t <= frame.t:
                writer.write_event(pending.pop(0))
    return path


START = 1_700_000_000_000


def expected(path: Path) -> dict:
    reader = RecordingReader(path)
    return {
        "header": reader.header,
        "complete": reader.complete,
        "duration": reader.duration,
        "frames": [frame_to_dict(frame) for frame in reader.frames()],
        "events": [event_to_dict(event) for event in reader.events()],
    }


def every_event() -> list:
    """One of each kind of event, for the text log of both languages."""
    a = PlayerRef("1", "Anna", Side.ALLIES)
    b = PlayerRef("2", "Boris", Side.AXIS)
    kinds = [
        {"cls": Kill, "killer": a, "victim": b, "weapon": "M1 GARAND"},
        {"cls": Kill, "killer": b, "victim": a, "weapon": "MG 42", "team_kill": True},
        {"cls": Kill, "killer": b, "victim": b, "weapon": "FALL"},
        {"cls": Chat, "player": a, "channel": ChatChannel.TEAM, "text": "hello"},
        {"cls": Chat, "player": a, "channel": ChatChannel.UNIT, "text": "squad", "unit": "ABLE"},
        {"cls": Connect, "player": PlayerRef("3", "Carl")},
        {"cls": Disconnect, "player": PlayerRef("3", "Carl")},
        {"cls": TeamSwitch, "name": "Boris", "old": Side.AXIS, "new": Side.NONE},
        {"cls": AdminCam, "player": a, "entered": True},
        {"cls": AdminCam, "player": a, "entered": False},
        {"cls": Kick, "name": "Boris", "reason": "AFK\nsecond line"},
        {"cls": Ban, "name": "Carl", "reason": "cheating"},
        {"cls": MatchStart, "map_name": "Foy", "mode": GameMode.WARFARE},
        {"cls": RoleChange, "player": a, "old": "Rifleman", "new": "Medic"},
        {"cls": UnitSwitch, "player": a, "old": "", "new": "ABLE"},
        {"cls": UnitSwitch, "player": a, "old": "ABLE", "new": ""},
        {"cls": UnitCreated, "side": Side.ALLIES, "unit": "ABLE"},
        {"cls": UnitDisbanded, "side": Side.AXIS, "unit": "BAKER"},
        {"cls": LevelUp, "player": a, "old": 10, "new": 11},
        {"cls": PlayerScore, "player": b, "score": Score(1, 2, 3, 4), "kills": 5, "deaths": 6},
        {"cls": ObjectiveCaptured, "side": Side.AXIS, "allied_score": 2, "axis_score": 3},
        {"cls": WarmupEnded},
        {"cls": LogLine, "text": "VOTESYS: Vote [3] completed. Result: X"},
        {
            "cls": MatchEnd,
            "map_name": "Foy",
            "mode": GameMode.WARFARE,
            "allied_score": 1,
            "axis_score": 4,
        },
    ]
    events = []
    for i, kind in enumerate(kinds):
        cls = kind.pop("cls")
        events.append(cls(t=i * SECOND, at=START + i * SECOND, **kind))
    # The log shows the server's clock, so a line the poll placed later can still come first.
    a_chat = {"player": a, "channel": ChatChannel.TEAM}
    events.append(Chat(t=44 * SECOND, at=START + 46 * SECOND, text="late", **a_chat))
    events.append(Chat(t=45 * SECOND, at=START + 45 * SECOND, text="early", **a_chat))
    return events


def every_event_frames() -> list[Frame]:
    session = Session("Test server", "foy_warfare", GameMode.WARFARE)
    crowd = [Player("1", "Anna", Side.ALLIES), Player("2", "Boris", Side.AXIS)]
    return [Frame.build(0, session, crowd), Frame.build(60 * SECOND, session, crowd)]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    events = [
        Kill(t=5 * SECOND, at=START + 5 * SECOND, killer=YATO, victim=NEON, weapon="M1 GARAND"),
        Chat(
            t=33 * SECOND,
            at=START + 33 * SECOND,
            player=YATO,
            channel=ChatChannel.TEAM,
            text="привет <script>",
        ),
        Kill(
            t=40 * SECOND,
            at=START + 40 * SECOND,
            killer=NEON,
            victim=YATO,
            weapon="KARABINER 98K",
            team_kill=False,
        ),
        Chat(
            t=61 * SECOND,
            at=START + 61 * SECOND,
            player=NEON,
            channel=ChatChannel.UNIT,
            text="done",
        ),
    ]
    warfare = write("warfare.lcast", warfare_frames(), events)
    write("conquest.lcast", conquest_frames(), [])
    write("events.lcast", every_event_frames(), every_event())
    field = field_frames()
    write("field.lcast", field, [])
    (OUT / "field_analysis.json").write_text(
        json.dumps(field_analysis(field), ensure_ascii=False, indent=1), encoding="utf-8"
    )
    data = warfare.read_bytes()
    (OUT / "cut.lcast").write_bytes(data[:-300])
    damaged = bytearray(data)
    middle = RecordingReader(warfare)._chunks[1]
    damaged[middle.offset + middle.size // 2] ^= 0xFF
    (OUT / "damaged.lcast").write_bytes(bytes(damaged))
    head = '{"k":"head","format":"lcast","version":2,"scale":10}'
    (OUT / "newer.lcast").write_bytes(pack_block([head], 0))
    (OUT / "not_lcast.lcast").write_bytes(b"this is not a recording")
    for name in ("warfare", "field", "events"):
        lines = render_log(RecordingReader(OUT / f"{name}.lcast"), UTC)
        (OUT / f"{name}.log.txt").write_text(
            "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
        )
    for name in ("warfare", "conquest", "cut", "damaged", "events"):
        stream = expected(OUT / f"{name}.lcast")
        (OUT / f"{name}.json").write_text(
            json.dumps(stream, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
