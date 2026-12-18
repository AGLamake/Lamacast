"""Writes the recordings that the Python and the TypeScript readers are both tested against.

Run it again only when the format changes: tests/fixtures/lcast/ holds the bytes and the
stream every reader must produce from them.
"""

import json
import random
from pathlib import Path

from lamacast.analysis import (
    build_spawn_timeline,
    detect_vehicles,
    side_stats,
    squad_stats,
)
from lamacast.catalog import load_catalog
from lamacast.model import (
    Chat,
    ChatChannel,
    Frame,
    GameMode,
    Kill,
    Morale,
    Player,
    PlayerRef,
    Position,
    Score,
    Session,
    Side,
    event_to_dict,
    frame_to_dict,
)
from lamacast.recording import RecordingReader, RecordingWriter
from lamacast.recording.blocks import pack_block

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
    with RecordingWriter(path, started=1_700_000_000_000) as writer:
        for frame in frames:
            writer.write_frame(frame)
            while pending and pending[0].t <= frame.t:
                writer.write_event(pending.pop(0))
    return path


def expected(path: Path) -> dict:
    reader = RecordingReader(path)
    return {
        "header": reader.header,
        "complete": reader.complete,
        "duration": reader.duration,
        "frames": [frame_to_dict(frame) for frame in reader.frames()],
        "events": [event_to_dict(event) for event in reader.events()],
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    events = [
        Kill(t=5 * SECOND, at=1, killer=YATO, victim=NEON, weapon="M1 GARAND"),
        Chat(t=33 * SECOND, at=2, player=YATO, channel=ChatChannel.TEAM, text="привет <script>"),
        Kill(
            t=40 * SECOND, at=3, killer=NEON, victim=YATO, weapon="KARABINER 98K", team_kill=False
        ),
        Chat(t=61 * SECOND, at=4, player=NEON, channel=ChatChannel.UNIT, text="done"),
    ]
    warfare = write("warfare.lcast", warfare_frames(), events)
    write("conquest.lcast", conquest_frames(), [])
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
    for name in ("warfare", "conquest", "cut", "damaged"):
        stream = expected(OUT / f"{name}.lcast")
        (OUT / f"{name}.json").write_text(
            json.dumps(stream, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
