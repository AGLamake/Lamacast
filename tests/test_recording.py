import asyncio
import gzip
import random
from pathlib import Path

import pytest

from lamacast.model import (
    AnyEvent,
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
)
from lamacast.recording import (
    FORMAT_VERSION,
    RecordingError,
    RecordingReader,
    RecordingVersionError,
    RecordingWriter,
)
from lamacast.recording.blocks import MAX_PLAIN, BlockInfo, pack_block
from lamacast.sources import RecordingSource, SourceError

SECOND = 1000
YATO = PlayerRef("1", "Yato", Side.ALLIES)
NEON = PlayerRef("2", "Neon", Side.AXIS)


def make_match(seconds: int = 100, players: int = 12, seed: int = 1) -> list[Frame]:
    """A random match: players walk, die and come back, some leave, scores grow."""
    rng = random.Random(seed)
    places = {
        i: [rng.randrange(-5000, 5000) * 10, rng.randrange(-5000, 5000) * 10, 0]
        for i in range(players)
    }
    kills = dict.fromkeys(range(players), 0)
    frames = []
    for second in range(seconds):
        crowd = []
        for i in range(players):
            if i == 3 and 20 <= second < 30:
                continue  # left and came back
            place = places[i]
            place[0] += rng.randrange(-5, 6) * 10
            place[1] += rng.randrange(-5, 6) * 10
            kills[i] += rng.random() < 0.02
            dead = rng.random() < 0.05
            crowd.append(
                Player(
                    id=f"id{i}",
                    name=f"Player {i}",
                    side=Side.ALLIES if i % 2 else Side.AXIS,
                    unit="ABLE",
                    kills=kills[i],
                    score=Score(combat=kills[i] * 10),
                    position=None if dead else Position(*place),
                )
            )
        session = Session(
            "Test", "foy_warfare", GameMode.WARFARE, allied_score=second // 40, match_time=second
        )
        frames.append(Frame.build(second * SECOND, session, crowd))
    return frames


def by_id(frame: Frame) -> dict[str, Player]:
    return {p.id: p for p in frame.players}


def record(path: Path, frames: list[Frame], events: list[AnyEvent] | None = None) -> None:
    pending = sorted(events or [], key=lambda e: e.t)
    with RecordingWriter(path, started=1_700_000_000_000) as writer:
        for frame in frames:
            writer.write_frame(frame)
            while pending and pending[0].t <= frame.t:
                writer.write_event(pending.pop(0))


def test_what_is_written_is_what_is_read(tmp_path: Path) -> None:
    frames = make_match()
    record(tmp_path / "m.lcast", frames)
    back = list(RecordingReader(tmp_path / "m.lcast").frames())
    assert [f.t for f in back] == [f.t for f in frames]
    for was, now in zip(frames, back, strict=True):
        assert now.session == was.session
        assert by_id(now) == by_id(was)


def test_events_come_back_once_and_in_order(tmp_path: Path) -> None:
    events: list[AnyEvent] = [
        Kill(t=5 * SECOND, at=1, killer=YATO, victim=NEON, weapon="M1 GARAND"),
        Chat(t=45 * SECOND, at=2, player=YATO, channel=ChatChannel.TEAM, text="hello <b>all</b>"),
        Kill(t=70 * SECOND, at=3, killer=NEON, victim=YATO, weapon="KAR98K", team_kill=False),
    ]
    record(tmp_path / "m.lcast", make_match(), events)
    assert RecordingReader(tmp_path / "m.lcast").events() == events


def test_the_header_carries_the_version_and_the_match(tmp_path: Path) -> None:
    record(tmp_path / "m.lcast", make_match(5))
    header = RecordingReader(tmp_path / "m.lcast").header
    assert header["format"] == "lcast"
    assert header["version"] == FORMAT_VERSION
    assert (header["map"], header["server"], header["scale"]) == ("foy_warfare", "Test", 10)
    assert header["started"] == 1_700_000_000_000


def test_the_file_is_an_ordinary_gzip_of_json_lines(tmp_path: Path) -> None:
    record(tmp_path / "m.lcast", make_match(5))
    with gzip.open(tmp_path / "m.lcast", "rt", encoding="utf-8") as file:
        kinds = [line.split('"')[3] for line in file]
    assert kinds[0] == "head"
    assert kinds[-1] == "end"
    assert "key" in kinds


def test_seeking_unpacks_one_chunk_not_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frames = make_match(200)
    record(tmp_path / "m.lcast", frames)
    reader = RecordingReader(tmp_path / "m.lcast")
    seen = []
    original = reader._read_block

    def counting(info: BlockInfo) -> list[str]:
        seen.append(info)
        return original(info)

    monkeypatch.setattr(reader, "_read_block", counting)
    frame = reader.frame_at(125 * SECOND)
    assert frame is not None
    assert by_id(frame) == by_id(frames[125])
    assert len(seen) == 1


def test_seeking_anywhere_matches_playing_from_the_start(tmp_path: Path) -> None:
    frames = make_match(100)
    record(tmp_path / "m.lcast", frames)
    reader = RecordingReader(tmp_path / "m.lcast")
    for second in (0, 1, 29, 30, 31, 59, 60, 99):
        frame = reader.frame_at(second * SECOND)
        assert frame is not None
        assert by_id(frame) == by_id(frames[second])


def test_time_between_frames_gives_the_earlier_one(tmp_path: Path) -> None:
    frames = make_match(10)
    record(tmp_path / "m.lcast", frames)
    reader = RecordingReader(tmp_path / "m.lcast")
    assert reader.frame_at(4500) is not None
    assert reader.frame_at(4500).t == 4000  # type: ignore[union-attr]
    assert reader.frame_at(-5).t == 0  # type: ignore[union-attr]
    assert reader.frame_at(10**9).t == 9000  # type: ignore[union-attr]


def test_playing_from_a_moment_runs_to_the_end(tmp_path: Path) -> None:
    record(tmp_path / "m.lcast", make_match(100))
    times = [f.t for f in RecordingReader(tmp_path / "m.lcast").frames_from(62 * SECOND)]
    assert times[0] == 62 * SECOND
    assert times[-1] == 99 * SECOND
    assert len(times) == 38


def test_duration_and_completeness(tmp_path: Path) -> None:
    record(tmp_path / "m.lcast", make_match(50))
    reader = RecordingReader(tmp_path / "m.lcast")
    assert reader.duration == 49 * SECOND
    assert reader.complete


def test_conquest_morale_and_the_changes_of_a_session_survive(tmp_path: Path) -> None:
    first = Session("S", "m", GameMode.CONQUEST, morale=Morale(100, 100, 100), match_time=1)
    second = Session("S", "m", GameMode.CONQUEST, morale=Morale(100, 90, 100), match_time=2)
    record(tmp_path / "m.lcast", [Frame.build(0, first, []), Frame.build(1000, second, [])])
    back = list(RecordingReader(tmp_path / "m.lcast").frames())
    assert [f.session for f in back] == [first, second]


def test_a_player_without_a_position_and_the_return_of_one(tmp_path: Path) -> None:
    session = Session("S", "m", GameMode.WARFARE)
    walker = Player("a", "A", Side.ALLIES, position=Position(100, 200, 0))
    frames = [
        Frame.build(0, session, [walker]),
        Frame.build(1000, session, [Player("a", "A", Side.ALLIES)]),
        Frame.build(2000, session, []),
        Frame.build(3000, session, [walker]),
    ]
    record(tmp_path / "m.lcast", frames)
    back = list(RecordingReader(tmp_path / "m.lcast").frames())
    assert [by_id(f) for f in back] == [by_id(f) for f in frames]


def test_positions_are_kept_to_ten_centimetres(tmp_path: Path) -> None:
    session = Session("S", "m", GameMode.WARFARE)
    player = Player("a", "A", Side.ALLIES, position=Position(1234, -5678, 91))
    record(tmp_path / "m.lcast", [Frame.build(0, session, [player])])
    (frame,) = RecordingReader(tmp_path / "m.lcast").frames()
    assert frame.players[0].position == Position(1230, -5680, 90)


def test_no_frames_leave_no_file(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path / "m.lcast") as writer:
        writer.write_event(Kill(t=0, at=None, killer=YATO, victim=NEON, weapon="x"))
    assert not (tmp_path / "m.lcast").exists()


def test_a_failed_first_write_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("os.fsync", broken)
    with pytest.raises(OSError, match="disk full"):
        record(tmp_path / "m.lcast", make_match(40))
    assert not (tmp_path / "m.lcast").exists()


def test_an_existing_recording_is_not_overwritten(tmp_path: Path) -> None:
    record(tmp_path / "m.lcast", make_match(5))
    size = (tmp_path / "m.lcast").stat().st_size
    with pytest.raises(FileExistsError):
        record(tmp_path / "m.lcast", make_match(40))
    assert (tmp_path / "m.lcast").stat().st_size == size


def test_frames_out_of_order_are_refused(tmp_path: Path) -> None:
    frames = make_match(3)
    writer = RecordingWriter(tmp_path / "m.lcast")
    writer.write_frame(frames[2])
    with pytest.raises(ValueError, match="time order"):
        writer.write_frame(frames[1])


def test_a_crash_keeps_everything_but_the_open_chunk(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path / "m.lcast")
    for frame in make_match(75):
        writer.write_frame(frame)  # never closed: no end row, last chunk not written
    reader = RecordingReader(tmp_path / "m.lcast")
    assert not reader.complete
    assert [f.t for f in reader.frames()][-1] == 59 * SECOND


def test_a_cut_off_file_reads_up_to_the_last_whole_block(tmp_path: Path) -> None:
    record(tmp_path / "m.lcast", make_match(100))
    data = (tmp_path / "m.lcast").read_bytes()
    (tmp_path / "cut.lcast").write_bytes(data[:-300])
    reader = RecordingReader(tmp_path / "cut.lcast")
    assert not reader.complete
    assert [f.t for f in reader.frames()][-1] >= 60 * SECOND


def test_a_damaged_chunk_is_skipped_and_the_rest_reads(tmp_path: Path) -> None:
    record(tmp_path / "m.lcast", make_match(100))
    reader = RecordingReader(tmp_path / "m.lcast")
    middle = reader._chunks[1]
    data = bytearray((tmp_path / "m.lcast").read_bytes())
    data[middle.offset + middle.size // 2] ^= 0xFF
    (tmp_path / "bad.lcast").write_bytes(bytes(data))
    times = [f.t // SECOND for f in RecordingReader(tmp_path / "bad.lcast").frames()]
    assert 10 in times
    assert 45 not in times
    assert 80 in times


@pytest.mark.parametrize("content", [b"", b"hello", b"\x1f\x8b" + bytes(40), bytes(100)])
def test_a_file_that_is_not_a_recording_is_refused(tmp_path: Path, content: bytes) -> None:
    (tmp_path / "x.lcast").write_bytes(content)
    with pytest.raises(RecordingError):
        RecordingReader(tmp_path / "x.lcast")


def test_a_plain_gzip_is_not_a_recording(tmp_path: Path) -> None:
    (tmp_path / "x.lcast").write_bytes(gzip.compress(b'{"k":"head"}\n'))
    with pytest.raises(RecordingError):
        RecordingReader(tmp_path / "x.lcast")


def test_a_newer_version_asks_for_an_update(tmp_path: Path) -> None:
    head = '{"k":"head","format":"lcast","version":2,"scale":10}'
    (tmp_path / "x.lcast").write_bytes(pack_block([head], 0))
    with pytest.raises(RecordingVersionError, match="update"):
        RecordingReader(tmp_path / "x.lcast")


def test_a_block_that_unpacks_to_too_much_is_refused(tmp_path: Path) -> None:
    head = '{"k":"head","format":"lcast","version":1,"scale":10}'
    bomb = pack_block(["x" * (MAX_PLAIN + 10)], 0)
    (tmp_path / "x.lcast").write_bytes(pack_block([head], 0) + bomb)
    reader = RecordingReader(tmp_path / "x.lcast")
    assert list(reader.frames()) == []


def test_a_block_that_claims_zero_size_does_not_loop(tmp_path: Path) -> None:
    block = bytearray(pack_block(['{"k":"head","format":"lcast","version":1,"scale":10}'], 0))
    block[16:20] = bytes(4)
    (tmp_path / "x.lcast").write_bytes(bytes(block))
    with pytest.raises(RecordingError):
        RecordingReader(tmp_path / "x.lcast")


def test_the_recording_is_small(tmp_path: Path) -> None:
    frames = make_match(300, players=60)
    record(tmp_path / "m.lcast", frames)
    assert (tmp_path / "m.lcast").stat().st_size < 400_000


def play(source: RecordingSource, count: int) -> tuple[list[Frame], list[AnyEvent]]:
    async def run() -> tuple[list[Frame], list[AnyEvent]]:
        frames, events = [], []
        for _ in range(count):
            frames.append(await source.read_frame())
            events += await source.read_events()
        return frames, events

    return asyncio.run(run())


def test_the_source_plays_frames_and_events_like_a_live_one(tmp_path: Path) -> None:
    events: list[AnyEvent] = [
        Kill(t=5 * SECOND, at=1, killer=YATO, victim=NEON, weapon="M1 GARAND"),
        Kill(t=8 * SECOND, at=2, killer=NEON, victim=YATO, weapon="M1 GARAND"),
    ]
    record(tmp_path / "m.lcast", make_match(20), events)
    frames, got = play(RecordingSource(tmp_path / "m.lcast"), 20)
    assert len(frames) == 20
    assert got == events


def test_the_source_can_seek_and_does_not_repeat_old_events(tmp_path: Path) -> None:
    events: list[AnyEvent] = [
        Kill(t=5 * SECOND, at=1, killer=YATO, victim=NEON, weapon="a"),
        Kill(t=15 * SECOND, at=2, killer=NEON, victim=YATO, weapon="b"),
    ]
    record(tmp_path / "m.lcast", make_match(20), events)
    source = RecordingSource(tmp_path / "m.lcast")
    source.seek(10 * SECOND)
    frames, got = play(source, 3)
    assert frames[0].t == 10 * SECOND
    assert got == []
    _, later = play(source, 4)
    assert [e.t for e in later] == [15 * SECOND]


def test_the_source_reports_the_end_and_a_bad_file(tmp_path: Path) -> None:
    record(tmp_path / "m.lcast", make_match(2))
    with pytest.raises(SourceError, match="over"):
        play(RecordingSource(tmp_path / "m.lcast"), 3)
    (tmp_path / "bad.lcast").write_bytes(b"nope")
    with pytest.raises(SourceError, match="cannot open"):
        RecordingSource(tmp_path / "bad.lcast")
