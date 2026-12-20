import asyncio
from pathlib import Path

import pytest

from lamacast.model import (
    AnyEvent,
    Frame,
    GameMode,
    Kill,
    Player,
    PlayerRef,
    Position,
    Session,
    Side,
)
from lamacast.recording import RecordingReader, RecordingWriter
from lamacast.service import (
    BackgroundRecorder,
    LivePacing,
    ObservationSession,
    ReplayPacing,
    Update,
)
from lamacast.service.session import place_events
from lamacast.sources import (
    RconSource,
    RecordingSource,
    SourceAuthError,
    SourceEndedError,
    SourceError,
)
from tests.fake_rcon import FakeRconServer

SECOND = 1000
YATO = PlayerRef("1", "Yato", Side.ALLIES)
NEON = PlayerRef("2", "Neon", Side.AXIS)


def kill(t: int, weapon: str = "M1 GARAND") -> Kill:
    return Kill(t=t, at=None, killer=YATO, victim=NEON, weapon=weapon)


def frame(second: int) -> Frame:
    walker = Player(
        "a", "A", Side.ALLIES, unit="ABLE", kills=second, position=Position(second * 100, 50, 0)
    )
    other = Player("b", "B", Side.AXIS, position=None if second % 3 == 0 else Position(0, 0, 0))
    return Frame.build(
        second * SECOND, Session("S", "foy_warfare", GameMode.WARFARE), [walker, other]
    )


class ScriptedSource:
    """Hands out prepared frames and events; at the end it says the stream is over."""

    def __init__(
        self, frames: list[Frame], events: dict[int, list[AnyEvent]] | None = None
    ) -> None:
        self._frames = iter(frames)
        self._events = events or {}
        self._index = -1
        self.failures: list[SourceError] = []

    async def read_frame(self) -> Frame:
        if self.failures:
            raise self.failures.pop(0)
        self._index += 1
        found = next(self._frames, None)
        if found is None:
            raise SourceEndedError("done")
        return found

    async def read_events(self) -> list[AnyEvent]:
        return self._events.get(self._index, [])


def run_session(session: ObservationSession) -> list[Update]:
    async def go() -> list[Update]:
        updates: list[Update] = []
        subscription = session.subscribe()
        runner = asyncio.create_task(session.run())
        async for update in subscription:
            updates.append(update)
        await runner
        return updates

    return asyncio.run(go())


def live(source: ScriptedSource, **options: object) -> ObservationSession:
    return ObservationSession(source, pacing=LivePacing(0), **options)  # type: ignore[arg-type]


def test_every_frame_arrives_with_its_analysis() -> None:
    updates = run_session(live(ScriptedSource([frame(i) for i in range(1, 6)])))
    assert [u.frame.t for u in updates] == [i * SECOND for i in range(1, 6)]
    assert updates[-1].allies.kills == 5
    assert updates[-1].allies.size == 1
    assert updates[-1].axis.size == 1


def test_events_come_with_the_frame_that_brought_them() -> None:
    source = ScriptedSource(
        [frame(i) for i in range(4)], {1: [kill(1000)], 2: [kill(1500), kill(2000)]}
    )
    updates = run_session(live(source))
    assert [len(u.events) for u in updates] == [0, 1, 2, 0]


def test_a_late_event_is_placed_inside_the_interval_of_its_frame() -> None:
    previous, current = frame(1), frame(2)
    placed = place_events([kill(100), kill(1500), kill(2500)], previous, current)
    assert [e.t for e in placed] == [1001, 1500, 2000]
    assert [e.t for e in place_events([kill(5)], None, current)] == [5]


def test_two_subscribers_get_the_same_stream() -> None:
    source = ScriptedSource([frame(i) for i in range(5)])
    session = live(source)

    async def go() -> tuple[list[Update], list[Update]]:
        first, second = session.subscribe(), session.subscribe()
        runner = asyncio.create_task(session.run())
        got_first = [u async for u in first]
        got_second = [u async for u in second]
        await runner
        return got_first, got_second

    first, second = asyncio.run(go())
    assert first == second
    assert len(first) == 5


def test_a_slow_subscriber_loses_the_oldest_updates_not_the_stream() -> None:
    session = live(ScriptedSource([frame(i) for i in range(10)]))

    async def go() -> tuple[list[Update], list[Update], int]:
        slow, quick = session.subscribe(maxsize=3), session.subscribe()
        runner = asyncio.create_task(session.run())
        got_quick = [u async for u in quick]
        await runner
        return [u async for u in slow], got_quick, slow.dropped

    slow, quick, dropped = asyncio.run(go())
    assert len(quick) == 10
    assert [u.frame.t for u in slow] == [8 * SECOND, 9 * SECOND]
    assert dropped == 8


def test_a_failing_read_is_retried() -> None:
    source = ScriptedSource([frame(i) for i in range(3)])
    source.failures = [SourceError("blip"), SourceError("blip")]
    updates = run_session(live(source, retry_delay=0, max_failures=5))
    assert len(updates) == 3


def test_a_source_that_keeps_failing_ends_the_session_with_the_error() -> None:
    source = ScriptedSource([frame(1)])
    source.failures = [SourceError("down")] * 5
    session = live(source, retry_delay=0, max_failures=3)
    with pytest.raises(SourceError, match="down"):
        run_session(session)


def test_a_rejected_password_is_not_retried() -> None:
    source = ScriptedSource([frame(1)])
    source.failures = [SourceAuthError("bad password")]
    with pytest.raises(SourceAuthError):
        run_session(live(source, retry_delay=0))
    assert source.failures == []


def test_subscribers_hear_the_end_even_when_the_session_fails() -> None:
    source = ScriptedSource([frame(1)])
    source.failures = [SourceAuthError("bad")]
    session = live(source)

    async def go() -> None:
        subscription = session.subscribe()
        with pytest.raises(SourceAuthError):
            await session.run()
        assert [u async for u in subscription] == []

    asyncio.run(go())


def test_stop_ends_the_session_and_the_subscribers() -> None:
    class Endless:
        index = 0

        async def read_frame(self) -> Frame:
            self.index += 1
            await asyncio.sleep(0)
            return frame(self.index)

        async def read_events(self) -> list[AnyEvent]:
            return []

    session = ObservationSession(Endless(), pacing=LivePacing(0))

    async def go() -> int:
        subscription = session.subscribe()
        runner = asyncio.create_task(session.run())
        count = 0
        async for _ in subscription:
            count += 1
            if count == 5:
                session.stop()
        await runner
        return count

    assert 5 <= asyncio.run(go()) < 50


def test_stopping_writes_the_whole_tail_of_the_recording(tmp_path: Path) -> None:
    frames = [frame(i) for i in range(1, 46)]
    source = ScriptedSource(frames, {40: [kill(44 * SECOND)]})
    writer = RecordingWriter(tmp_path / "m.lcast")
    session = live(source, recorder=BackgroundRecorder(writer))

    async def go() -> None:
        subscription = session.subscribe()
        runner = asyncio.create_task(session.run())
        async for update in subscription:
            if update.frame.t == 43 * SECOND:
                session.stop()
        await runner

    asyncio.run(go())
    reader = RecordingReader(tmp_path / "m.lcast")
    times = [f.t for f in reader.frames()]
    assert times[-1] >= 43 * SECOND  # the open chunk was written, not lost
    assert reader.complete


def test_a_cancelled_session_still_finishes_the_recording(tmp_path: Path) -> None:
    class Endless:
        index = 0

        async def read_frame(self) -> Frame:
            self.index += 1
            await asyncio.sleep(0.001)
            return frame(self.index)

        async def read_events(self) -> list[AnyEvent]:
            return []

    writer = RecordingWriter(tmp_path / "m.lcast")
    session = ObservationSession(
        Endless(), recorder=BackgroundRecorder(writer), pacing=LivePacing(0)
    )

    async def go() -> None:
        runner = asyncio.create_task(session.run())
        await asyncio.sleep(0.2)
        runner.cancel()
        with pytest.raises(asyncio.CancelledError):
            await runner

    asyncio.run(go())
    assert RecordingReader(tmp_path / "m.lcast").complete


def test_a_failing_disk_does_not_stop_the_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("os.fsync", broken)
    recorder = BackgroundRecorder(RecordingWriter(tmp_path / "m.lcast"))
    updates = run_session(live(ScriptedSource([frame(i) for i in range(1, 70)]), recorder=recorder))
    assert len(updates) == 69
    assert recorder.error is not None


def test_replay_pacing_keeps_the_gaps_of_the_recording() -> None:
    pacing = ReplayPacing(speed=2.0)
    assert pacing.before_publish(None, frame(5)) == 0
    assert pacing.before_publish(frame(1), frame(4)) == 1.5
    assert ReplayPacing(0).before_publish(frame(1), frame(4)) == 0


def record_live(path: Path, source: ScriptedSource) -> list[Update]:
    writer = RecordingWriter(path)
    return run_session(live(source, recorder=BackgroundRecorder(writer)))


def replay(path: Path) -> list[Update]:
    return run_session(ObservationSession(RecordingSource(path), pacing=ReplayPacing(0)))


def test_a_recording_replays_into_the_same_stream_it_was_made_from(tmp_path: Path) -> None:
    frames = [frame(i) for i in range(1, 80)]
    events: dict[int, list[AnyEvent]] = {
        2: [kill(2000)],
        5: [kill(400), kill(5000)],  # the first one is late and is moved into its frame's interval
        40: [kill(40_000, "KAR98K")],
    }
    seen = record_live(tmp_path / "m.lcast", ScriptedSource(frames, events))
    again = replay(tmp_path / "m.lcast")
    assert len(seen) == len(again) == 79
    for was, now in zip(seen, again, strict=True):
        assert now.frame.t == was.frame.t
        assert {p.id: p for p in now.frame.players} == {p.id: p for p in was.frame.players}
        assert now.events == was.events
        assert now.spawns == was.spawns
        assert now.vehicles == was.vehicles
        assert (now.allies, now.axis) == (was.allies, was.axis)


def tens(value: int) -> int:
    return round(value / 10) * 10


def quantized(frame_: Frame) -> dict[str, tuple[int, int, int] | None]:
    """Positions as a recording keeps them: to 10 cm."""
    return {
        p.id: None
        if p.position is None
        else (tens(p.position.x), tens(p.position.y), tens(p.position.z))
        for p in frame_.players
    }


def test_the_stream_from_the_rcon_server_matches_the_replay(
    fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    ticks = iter(float(i) for i in range(100))

    async def go() -> list[Update]:
        source = RconSource(
            fake_rcon.host, fake_rcon.port, fake_rcon.password, clock=lambda: next(ticks)
        )
        session = ObservationSession(
            source,
            recorder=BackgroundRecorder(RecordingWriter(tmp_path / "rcon.lcast")),
            pacing=LivePacing(0),
        )
        await source.connect()
        try:
            subscription = session.subscribe()
            runner = asyncio.create_task(session.run())
            got = []
            async for update in subscription:
                got.append(update)
                if len(got) == 4:
                    session.stop()
            await runner
            return got
        finally:
            source.close()

    seen = asyncio.run(go())
    again = replay(tmp_path / "rcon.lcast")
    assert len(seen) == len(again) >= 4
    for was, now in zip(seen, again, strict=True):
        assert now.frame.t == was.frame.t
        assert now.frame.session == was.frame.session
        assert quantized(now.frame) == quantized(was.frame)
        assert now.events == was.events
        assert (now.allies.kills, now.axis.kills) == (was.allies.kills, was.axis.kills)
    assert any(u.events for u in seen)


def test_a_stream_without_pauses_still_lets_other_tasks_run() -> None:
    async def go() -> int:
        frames = [frame(i) for i in range(1, 200)]
        session = ObservationSession(ScriptedSource(frames), pacing=ReplayPacing(0))
        ticks = 0

        async def other() -> None:
            nonlocal ticks
            while True:
                ticks += 1
                await asyncio.sleep(0)

        ticker = asyncio.create_task(other())
        await session.run()
        ticker.cancel()
        return ticks

    assert asyncio.run(go()) > 100
