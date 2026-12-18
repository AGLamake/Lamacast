import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from lamacast.model import Chat, Kill, Position, Side
from lamacast.recording import RecordingReader
from lamacast.recording.convert import SkippedFileError, convert_all, convert_file, expand

KILL = (
    "[213 ms (1768743298)] KILL: Neon(Axis/76561198000000002) -> "
    "Yato(Allies/76561198000000001) with KARABINER 98K"
)
CHAT = "[200 ms (1768743300)] CHAT[Team][Yato(Allies/76561198000000001)]: hello"


def player(player_id: str, team: str, x: float = 0, y: float = 0) -> dict[str, object]:
    return {
        "id": player_id,
        "name": f"P{player_id}",
        "team": team,
        "unit": "ABLE",
        "role": "Rifleman",
        "kills": 1,
        "deaths": 0,
        "position": {"x": x, "y": y, "z": 0},
    }


def row(stamp: float, x: float, entries: list[str]) -> dict[str, object]:
    lines = [{"raw": raw, "relative_time_ms": -50.0} for raw in entries]
    return {
        "timestamp": stamp,
        "relative_time": 0,
        "session": {"server_name": "S", "map_name": "foy_warfare", "team_allied_score": 2},
        "players": [player("1", "US", x, 50), player("2", "Germany")],
        "kills": [e for e, raw in zip(lines, entries, strict=True) if "KILL" in raw],
        "chat": [e for e, raw in zip(lines, entries, strict=True) if "CHAT" in raw],
    }


def write(path: Path, rows: Sequence[object], tail: str = "") -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows) + tail, encoding="utf-8")
    return path


def test_frames_players_and_session_are_converted(tmp_path: Path) -> None:
    source = write(tmp_path / "a.jsonl", [row(100.0, 1000, []), row(101.0, 1500, [])])
    convert_file(source, tmp_path / "a.lcast")
    reader = RecordingReader(tmp_path / "a.lcast")
    first, second = reader.frames()
    assert (first.t, second.t) == (0, 1000)
    assert first.session.map_name == "foy_warfare"
    assert first.session.allied_score == 2
    by_side = {p.id: p.side for p in first.players}
    assert by_side == {"1": Side.ALLIES, "2": Side.AXIS}
    assert second.get("1").position == Position(1500, 50, 0)  # type: ignore[union-attr]
    assert second.get("2").position is None  # type: ignore[union-attr]


def test_a_line_repeated_in_every_frame_becomes_one_event(tmp_path: Path) -> None:
    rows = [row(100.0 + i, 0, [KILL, CHAT][: i + 1 if i < 2 else 2]) for i in range(5)]
    convert_file(write(tmp_path / "a.jsonl", rows), tmp_path / "a.lcast")
    events = RecordingReader(tmp_path / "a.lcast").events()
    assert [type(e) for e in events] == [Kill, Chat]
    assert events[0].t == 0  # seen 50 ms before the first frame: not before the start


def test_the_clock_never_goes_back(tmp_path: Path) -> None:
    rows = [row(100.0, 0, []), row(105.0, 0, []), row(103.0, 0, []), row(106.0, 0, [])]
    convert_file(write(tmp_path / "a.jsonl", rows), tmp_path / "a.lcast")
    times = [f.t for f in RecordingReader(tmp_path / "a.lcast").frames()]
    assert times == sorted(times)
    assert times[-1] == 6000


def test_broken_lines_are_counted_and_left_out(tmp_path: Path) -> None:
    source = write(
        tmp_path / "a.jsonl",
        [
            row(100.0, 0, []),
            {"timestamp": 101.0, "session": None, "players": []},
            row(102.0, 0, []),
        ],
        tail='{"timestamp": 103.0, "ses',
    )
    result = convert_file(source, tmp_path / "a.lcast")
    assert (result.frames, result.skipped_lines) == (2, 2)


def test_an_empty_file_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "a.jsonl").write_bytes(b"")
    with pytest.raises(SkippedFileError, match="empty"):
        convert_file(tmp_path / "a.jsonl", tmp_path / "a.lcast")
    assert not list(tmp_path.glob("*.lcast*"))


def test_a_file_with_no_frames_leaves_nothing(tmp_path: Path) -> None:
    (tmp_path / "a.jsonl").write_text("garbage\n{}\n", encoding="utf-8")
    with pytest.raises(SkippedFileError, match="no readable"):
        convert_file(tmp_path / "a.jsonl", tmp_path / "a.lcast")
    assert not list(tmp_path.glob("*.lcast*"))


def test_bad_files_warn_and_do_not_stop_the_rest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty.jsonl"
    empty.write_bytes(b"")
    broken = tmp_path / "broken.jsonl"
    broken.write_text("not json\n", encoding="utf-8")
    good = write(tmp_path / "good.jsonl", [row(1.0, 0, []), row(2.0, 0, [])])
    assert convert_all([empty, broken, good], None) == 2
    captured = capsys.readouterr()
    assert "empty.jsonl: the file is empty" in captured.err
    assert "broken.jsonl: no readable frames" in captured.err
    assert "good.jsonl" in captured.out
    assert (tmp_path / "good.lcast").exists()


def test_an_existing_result_is_not_replaced(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = write(tmp_path / "a.jsonl", [row(1.0, 0, [])])
    (tmp_path / "a.lcast").write_bytes(b"mine")
    assert convert_all([source], None) == 1
    assert (tmp_path / "a.lcast").read_bytes() == b"mine"
    assert "already exists" in capsys.readouterr().err


def test_a_folder_stands_for_its_jsonl_files(tmp_path: Path) -> None:
    write(tmp_path / "b.jsonl", [row(1.0, 0, [])])
    write(tmp_path / "a.jsonl", [row(1.0, 0, [])])
    (tmp_path / "notes.txt").write_text("x")
    single = tmp_path / "b.jsonl"
    assert expand([tmp_path]) == [tmp_path / "a.jsonl", tmp_path / "b.jsonl"]
    assert expand([single]) == [single]


def test_results_go_to_the_chosen_folder(tmp_path: Path) -> None:
    source = write(tmp_path / "a.jsonl", [row(1.0, 0, []), row(2.0, 0, [])])
    assert convert_all([source], tmp_path / "out") == 0
    assert (tmp_path / "out" / "a.lcast").exists()


def test_the_sample_recording_converts_and_shrinks(recordings: Path, tmp_path: Path) -> None:
    source = recordings / "sample_warfare.jsonl"
    result = convert_file(source, tmp_path / "s.lcast")
    assert result.frames == 5
    assert result.events > 0
    assert (tmp_path / "s.lcast").stat().st_size < source.stat().st_size / 4
