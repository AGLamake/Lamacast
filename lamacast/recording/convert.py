"""Converts recordings of the old prototype (.jsonl, one full frame per line) to .lcast."""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lamacast.model import AnyEvent, Frame, GameMode, Player, Position, Score, Session, Side
from lamacast.recording.writer import RecordingWriter
from lamacast.sources.log_parse import parse_event, split_line
from lamacast.sources.rcon_parse import parse_mode

ALLIES = {"us", "soviet", "soviet union", "great britain", "british", "8th army", "canada"}
AXIS = {"germany", "dak", "afrika korps"}
FACTION_NAMES: dict[Any, str] = {
    0: "Germany",
    1: "US",
    2: "Soviet",
    4: "DAK",
    5: "British",
    6: "Canada",
}
Json = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Converted:
    frames: int
    events: int
    skipped_lines: int


class SkippedFileError(Exception):
    """The file has nothing to convert; the message says why."""


def side_of(team: str) -> Side:
    name = team.lower()
    return Side.ALLIES if name in ALLIES else Side.AXIS if name in AXIS else Side.NONE


def player_of(data: Json) -> Player:
    place = data.get("position") or {}
    x, y, z = (round(place.get(axis, 0)) for axis in "xyz")
    return Player(
        id=str(data["id"]),
        name=str(data["name"]),
        side=side_of(str(data.get("team", ""))),
        faction=str(data.get("team", "")),
        clan_tag=str(data.get("clantag", "")),
        unit=str(data.get("unit", "")),
        role=str(data.get("role", "")),
        loadout=str(data.get("loadout", "")),
        level=int(data.get("level", 0)),
        kills=int(data.get("kills", 0)),
        deaths=int(data.get("deaths", 0)),
        score=Score(
            int(data.get("combat_score", 0)),
            int(data.get("offense_score", 0)),
            int(data.get("defense_score", 0)),
            int(data.get("support_score", 0)),
        ),
        position=Position(x, y, z) if (x, y, z) != (0, 0, 0) else None,
    )


def mode_of(map_name: str) -> GameMode:
    """The mode is a word of the layer name: "utahbeach_warfare_night"."""
    modes = (parse_mode(word) for word in map_name.split("_"))
    return next((mode for mode in modes if mode is not GameMode.UNKNOWN), GameMode.UNKNOWN)


def session_of(data: Json, players: tuple[Player, ...]) -> Session:
    map_name = str(data.get("map_name", ""))
    return Session(
        server_name=str(data.get("server_name", "")),
        map_name=map_name,
        mode=mode_of(map_name),
        allied_faction=FACTION_NAMES.get(data.get("allied_faction"), ""),
        axis_faction=FACTION_NAMES.get(data.get("axis_faction"), ""),
        allied_score=int(data.get("team_allied_score", 0)),
        axis_score=int(data.get("team_axis_score", 0)),
        allied_players=sum(p.side is Side.ALLIES for p in players),
        axis_players=sum(p.side is Side.AXIS for p in players),
    )


class EventCollector:
    """Each frame of the old format repeats the last few log lines; this keeps each one once."""

    def __init__(self) -> None:
        self._given: Counter[tuple[int, str]] = Counter()

    def new_events(self, row: Json, t: int) -> list[AnyEvent]:
        lines = [(entry, split_line(str(entry.get("raw", "")))) for entry in self._entries(row)]
        here = Counter(key for _, key in lines if key)
        events = []
        for entry, key in lines:
            if key is None or here[key] <= self._given[key]:
                continue
            here[key] -= 1
            at = t + min(round(float(entry.get("relative_time_ms", 0))), 0)
            if event := parse_event(key[0], key[1], max(at, 0)):
                events.append(event)
        for key, count in Counter(key for _, key in lines if key).items():
            self._given[key] = max(self._given[key], count)
        return events

    @staticmethod
    def _entries(row: Json) -> list[Json]:
        return [e for part in ("kills", "chat") for e in row.get(part) or [] if isinstance(e, dict)]


def read_rows(path: Path) -> Iterator[Json | None]:
    """Parsed lines of the file; None for a line that is not a frame (cut off, garbage)."""
    with path.open(encoding="utf-8", errors="replace") as file:
        for line in file:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                yield None
                continue
            yield row if isinstance(row, dict) and row.get("session") and "players" in row else None


def convert_file(source: Path, target: Path) -> Converted:
    """Write `target` from `source`. The result appears only when it is whole."""
    if source.stat().st_size == 0:
        raise SkippedFileError("the file is empty")
    part = target.with_name(target.name + ".part")
    part.unlink(missing_ok=True)
    try:
        result = _convert(source, part)
        part.replace(target)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return result


def _convert(source: Path, part: Path) -> Converted:
    collector, frames, events, skipped = EventCollector(), 0, 0, 0
    first_stamp, last_t = 0.0, 0
    with RecordingWriter(part, started=0) as writer:
        for row in read_rows(source):
            if row is None:
                skipped += 1
                continue
            try:
                players = tuple(player_of(p) for p in row["players"])
                stamp = float(row["timestamp"])
                frame_session = session_of(row["session"], players)
            except (KeyError, TypeError, ValueError):
                skipped += 1
                continue
            if frames == 0:
                first_stamp = stamp
                writer.started = int(stamp * 1000)
            # The clock of the file can jump back (relative_time was unreliable); never go back.
            last_t = max(last_t, round((stamp - first_stamp) * 1000))
            writer.write_frame(Frame.build(last_t, frame_session, players))
            frames += 1
            for event in collector.new_events(row, last_t):
                writer.write_event(event)
                events += 1
    if frames == 0:
        part.unlink(missing_ok=True)
        raise SkippedFileError("no readable frames")
    return Converted(frames, events, skipped)


def megabytes(path: Path) -> float:
    return path.stat().st_size / 1_000_000


def convert_all(sources: list[Path], folder: Path | None) -> int:
    """Convert every file; returns how many were left unconverted (with a warning each)."""
    failed = 0
    for source in sources:
        target = (folder or source.parent) / (source.name.removesuffix(".jsonl") + ".lcast")
        if target.exists():
            print(f"warning: {source.name}: {target.name} already exists, skipped", file=sys.stderr)
            failed += 1
            continue
        try:
            done = convert_file(source, target)
        except SkippedFileError as reason:
            print(f"warning: {source.name}: {reason}, skipped", file=sys.stderr)
            failed += 1
            continue
        except OSError as error:
            print(f"warning: {source.name}: {error.strerror or error}, skipped", file=sys.stderr)
            failed += 1
            continue
        note = f", {done.skipped_lines} broken lines left out" if done.skipped_lines else ""
        print(
            f"{source.name}: {megabytes(source):.1f} MB -> {megabytes(target):.1f} MB, "
            f"{done.frames} frames, {done.events} events{note}"
        )
    return failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert prototype .jsonl recordings to .lcast")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument(
        "-o", "--out", type=Path, help="folder for the results (default: beside the source)"
    )
    args = parser.parse_args(argv)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    return 1 if convert_all(args.files, args.out) else 0


if __name__ == "__main__":
    sys.exit(main())
