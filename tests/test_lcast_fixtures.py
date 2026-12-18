"""The shared recordings: the Python reader must give the stream stored beside each file.

The TypeScript reader in web/ is tested against the same files, so the two stay in step.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from lamacast.model import event_to_dict, frame_to_dict
from lamacast.recording import RecordingError, RecordingReader, RecordingVersionError

LCAST = Path(__file__).parent / "fixtures" / "lcast"


@pytest.mark.parametrize("name", ["warfare", "conquest", "cut", "damaged"])
def test_the_reader_gives_the_stored_stream(name: str) -> None:
    stored: dict[str, Any] = json.loads((LCAST / f"{name}.json").read_text(encoding="utf-8"))
    reader = RecordingReader(LCAST / f"{name}.lcast")
    assert reader.header == stored["header"]
    assert reader.complete == stored["complete"]
    assert reader.duration == stored["duration"]
    assert [frame_to_dict(f) for f in reader.frames()] == stored["frames"]
    assert [event_to_dict(e) for e in reader.events()] == stored["events"]


def test_the_stored_streams_have_what_the_readers_must_handle() -> None:
    warfare = json.loads((LCAST / "warfare.json").read_text(encoding="utf-8"))
    assert len(warfare["frames"]) == 62
    assert len(warfare["events"]) == 4
    assert any(p["pos"] is None for f in warfare["frames"] for p in f["players"])
    assert not json.loads((LCAST / "cut.json").read_text(encoding="utf-8"))["complete"]
    damaged = json.loads((LCAST / "damaged.json").read_text(encoding="utf-8"))
    assert len(damaged["frames"]) < 62


def test_a_newer_file_and_a_foreign_file_are_refused() -> None:
    with pytest.raises(RecordingVersionError):
        RecordingReader(LCAST / "newer.lcast")
    with pytest.raises(RecordingError):
        RecordingReader(LCAST / "not_lcast.lcast")


def test_the_analysis_of_the_field_recording_is_the_stored_one() -> None:
    from lamacast.analysis import build_spawn_timeline, detect_vehicles
    from lamacast.catalog import load_catalog

    stored = json.loads((LCAST / "field_analysis.json").read_text(encoding="utf-8"))
    frames = list(RecordingReader(LCAST / "field.lcast").frames())
    timeline = build_spawn_timeline(frames)
    for second, spawns in stored["spawns"].items():
        found = sorted(
            [round(s.x), round(s.y), s.side.value, s.kind.value, s.count]
            for s in timeline.at(int(second) * 1000)
        )
        assert found == spawns
    for second, vehicles in stored["vehicles"].items():
        found = sorted(
            [v.x, v.y, v.kind.value, len(v.crew)]
            for v in detect_vehicles(frames[int(second)].players, load_catalog())
        )
        assert found == vehicles
