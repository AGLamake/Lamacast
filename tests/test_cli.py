import asyncio
import json
from pathlib import Path
from types import TracebackType
from typing import Any

import pytest

from lamacast import cli
from lamacast.model import AnyEvent, Frame, GameMode, MatchEnd, Player, Position, Session, Side
from lamacast.recording import RecordingReader
from lamacast.sources import RconSource, SourceEndedError
from tests.fake_rcon import FakeRconServer

SECOND = 1000


def frame(second: int, map_name: str = "foy_warfare") -> Frame:
    player = Player("a", "A", Side.ALLIES, position=Position(second * 100, 0, 0))
    return Frame.build(second * SECOND, Session("S", map_name, GameMode.WARFARE), [player])


class Match:
    """A source that plays prepared frames, then reports the end; also an async context."""

    def __init__(
        self, frames: list[Frame], events: dict[int, list[AnyEvent]] | None = None
    ) -> None:
        self.frames, self.events, self.index = frames, events or {}, -1
        self.closed = False

    async def __aenter__(self) -> "Match":
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.closed = True

    async def read_frame(self) -> Frame:
        await asyncio.sleep(0.005)  # the server takes a moment, the recorder keeps up
        self.index += 1
        if self.index >= len(self.frames):
            raise SourceEndedError("done")
        return self.frames[self.index]

    async def read_events(self) -> list[AnyEvent]:
        return self.events.get(self.index, [])


def test_the_recording_runs_to_the_end_of_the_match(tmp_path: Path) -> None:
    ending = MatchEnd(
        t=9 * SECOND,
        at=None,
        map_name="FOY",
        mode=GameMode.WARFARE,
        allied_score=5,
        axis_score=0,
    )
    match = Match([frame(i) for i in range(1, 30)], {8: [ending]})
    asyncio.run(cli.record(match, tmp_path / "m.lcast", 0))
    times = [f.t for f in RecordingReader(tmp_path / "m.lcast").frames()]
    assert 9 * SECOND <= times[-1] <= 11 * SECOND  # stopped right after the end
    assert match.closed


def test_a_new_map_ends_the_recording(tmp_path: Path) -> None:
    frames = [frame(i) for i in range(1, 6)] + [frame(6, "utahbeach_warfare")]
    asyncio.run(cli.record(Match(frames), tmp_path / "m.lcast", 0))
    reader = RecordingReader(tmp_path / "m.lcast")
    assert reader.complete
    assert [f.t for f in reader.frames()][-1] == 6 * SECOND


def test_stopping_with_ctrl_c_finishes_the_file(tmp_path: Path) -> None:
    class Slow(Match):
        async def read_frame(self) -> Frame:
            await asyncio.sleep(0.01)
            self.index += 1
            return frame(self.index + 1)

    async def go() -> None:
        task = asyncio.create_task(cli.record(Slow([]), tmp_path / "m.lcast", 0))
        await asyncio.sleep(0.3)
        task.cancel()  # what asyncio.run does on Ctrl+C
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(go())
    assert RecordingReader(tmp_path / "m.lcast").complete


def test_ctrl_c_is_a_normal_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def interrupted(coroutine: Any) -> None:
        coroutine.close()
        raise KeyboardInterrupt

    monkeypatch.setattr(asyncio, "run", interrupted)
    monkeypatch.setenv(cli.PASSWORD_VARIABLE, "pw")
    code = cli.main(["record", "--host", "127.0.0.1", "--port", "1", "-o", str(tmp_path)])
    assert code == 0
    assert "nothing was recorded" in capsys.readouterr().out


def test_record_from_a_server_writes_a_readable_file(
    fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    source = RconSource(fake_rcon.host, fake_rcon.port, fake_rcon.password)

    async def go() -> None:
        task = asyncio.create_task(cli.record(source, tmp_path / "m.lcast", 0.05))
        await asyncio.sleep(0.5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(go())
    reader = RecordingReader(tmp_path / "m.lcast")
    assert reader.complete
    assert reader.header["map"] == "foy_warfare"
    assert len(list(reader.frames())) > 3


def test_a_wrong_password_is_reported_not_raised(
    fake_rcon: FakeRconServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(cli.PASSWORD_VARIABLE, "wrong")
    args = ["record", "--host", fake_rcon.host, "--port", str(fake_rcon.port), "-o", str(tmp_path)]
    assert cli.main(args) == 1
    assert "error:" in capsys.readouterr().err
    assert not list(tmp_path.glob("*.lcast"))


def test_convert_takes_a_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    row = {
        "timestamp": 1.0,
        "session": {"server_name": "S", "map_name": "foy_warfare"},
        "players": [{"id": "1", "name": "A", "team": "US", "position": {"x": 1, "y": 2, "z": 3}}],
    }
    for name, stamps in (("a", (1.0, 2.0)), ("b", (5.0, 6.0))):
        lines = [json.dumps(row | {"timestamp": t}) for t in stamps]
        (tmp_path / f"{name}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (tmp_path / "empty.jsonl").write_bytes(b"")
    assert cli.main(["convert", str(tmp_path), "-o", str(tmp_path / "out")]) == 1
    captured = capsys.readouterr()
    assert "empty.jsonl: the file is empty" in captured.err
    assert sorted(p.name for p in (tmp_path / "out").glob("*.lcast")) == ["a.lcast", "b.lcast"]


def test_a_command_is_required() -> None:
    with pytest.raises(SystemExit):
        cli.main([])


FIXTURES = Path(__file__).parent / "fixtures" / "lcast"


def test_export_log_writes_the_text_log_beside_the_recording(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    recording = tmp_path / "match.lcast"
    recording.write_bytes((FIXTURES / "warfare.lcast").read_bytes())
    assert cli.main(["export-log", str(recording), "--utc-offset", "0"]) == 0
    written = (tmp_path / "match.log.txt").read_text(encoding="utf-8")
    assert written == (FIXTURES / "warfare.log.txt").read_text(encoding="utf-8")
    assert "saved" in capsys.readouterr().out


def test_export_log_shifts_the_times_to_the_asked_zone(tmp_path: Path) -> None:
    out = tmp_path / "log.txt"
    cli.main(["export-log", str(FIXTURES / "warfare.lcast"), "-o", str(out), "--utc-offset", "3"])
    assert out.read_text(encoding="utf-8").splitlines()[1].startswith("01:13:25 - Wed, Nov 15")


def test_export_log_says_so_about_a_file_that_is_not_a_recording(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["export-log", str(FIXTURES / "not_lcast.lcast")]) == 1
    assert capsys.readouterr().err.startswith("error:")
    assert cli.main(["export-log", str(tmp_path / "missing.lcast")]) == 1
