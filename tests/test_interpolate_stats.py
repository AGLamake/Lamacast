import json
from pathlib import Path
from typing import Any

import pytest

from lamacast.analysis import (
    interpolate_position,
    positions_at,
    side_stats,
    squad_stats,
    stats_of,
)
from lamacast.model import Frame, GameMode, Player, Position, Score, Session, Side

SESSION = Session("s", "foy_warfare", GameMode.WARFARE)


def stand(player_id: str, x: int | None = None, y: int = 0, z: int = 0) -> Player:
    place = None if x is None else Position(x, y, z)
    return Player(player_id, player_id, Side.ALLIES, position=place)


def frame(t: int, *players: Player) -> Frame:
    return Frame.build(t, SESSION, players)


def test_halfway_between_two_frames() -> None:
    place = interpolate_position(stand("a", 0, 0, 0), stand("a", 1000, 200, -100), 0.5)
    assert place == Position(500, 100, -50)


def test_the_ends_are_the_frames_themselves() -> None:
    before, after = stand("a", 100, 200), stand("a", 300, 600)
    assert interpolate_position(before, after, 0.0) == before.position
    assert interpolate_position(before, after, 1.0) == after.position


def test_a_player_off_the_map_has_no_place() -> None:
    assert interpolate_position(stand("a"), stand("a", 5), 0.5) is None
    assert interpolate_position(stand("a", 5), stand("a"), 0.5) is None


def test_a_respawn_far_away_is_not_a_walk() -> None:
    before, after = stand("a", 0, 0), stand("a", 90_000, 0)
    assert interpolate_position(before, after, 0.5) == before.position


def test_positions_at_a_moment_between_frames() -> None:
    first = frame(0, stand("a", 0), stand("b", 0), stand("c", 7))
    second = frame(1000, stand("a", 1000), stand("b"), stand("d", 9))
    assert positions_at(first, second, 250) == {"a": Position(250, 0, 0)}


def test_time_outside_the_frames_is_clamped() -> None:
    first, second = frame(1000, stand("a", 0)), frame(2000, stand("a", 100))
    assert positions_at(first, second, 0)["a"].x == 0
    assert positions_at(first, second, 5000)["a"].x == 100


def test_two_frames_at_one_moment_do_not_divide_by_zero() -> None:
    first, second = frame(1000, stand("a", 0)), frame(1000, stand("a", 100))
    assert positions_at(first, second, 1000)["a"].x == 0


def test_kills_deaths_and_kd() -> None:
    players = [
        Player("a", "a", Side.ALLIES, kills=6, deaths=2),
        Player("b", "b", Side.ALLIES, kills=3, deaths=1),
    ]
    stats = stats_of(players)
    assert (stats.size, stats.kills, stats.deaths, stats.kd) == (2, 9, 3, 3.0)


def test_kd_without_deaths_is_the_kills() -> None:
    assert stats_of([Player("a", "a", Side.AXIS, kills=4)]).kd == 4.0
    assert stats_of([]).kd == 0.0


def test_score_columns_are_added_up() -> None:
    players = [
        Player("a", "a", Side.AXIS, score=Score(1, 2, 3, 4)),
        Player("b", "b", Side.AXIS, score=Score(10, 20, 30, 40)),
    ]
    assert stats_of(players).score == Score(11, 22, 33, 44)


def test_sides_and_squads_are_counted_apart() -> None:
    players = [
        Player("a", "a", Side.ALLIES, unit="ABLE", kills=1),
        Player("b", "b", Side.ALLIES, unit="ABLE", kills=2),
        Player("c", "c", Side.ALLIES, unit="BAKER", kills=4),
        Player("d", "d", Side.ALLIES, kills=8),
        Player("e", "e", Side.AXIS, unit="ABLE", kills=16),
    ]
    assert side_stats(players, Side.ALLIES).kills == 15
    squads = squad_stats(players, Side.ALLIES)
    assert {unit: s.kills for unit, s in squads.items()} == {"ABLE": 3, "BAKER": 4}


def last_frame(path: Path) -> dict[str, Any]:
    line = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln][-1]
    frame_data: dict[str, Any] = json.loads(line)
    return frame_data


@pytest.mark.parametrize(("team", "side"), [("US", Side.ALLIES), ("Germany", Side.AXIS)])
def test_totals_match_the_server_data(recordings: Path, team: str, side: Side) -> None:
    raw = last_frame(recordings / "sample_warfare.jsonl")["players"]
    players = [
        Player(
            p["id"],
            p["name"],
            Side.ALLIES if p["team"] == "US" else Side.AXIS,
            unit=p["unit"],
            kills=p["kills"],
            deaths=p["deaths"],
            score=Score(
                p["combat_score"], p["offense_score"], p["defense_score"], p["support_score"]
            ),
        )
        for p in raw
    ]
    mine = [p for p in raw if p["team"] == team]
    stats = side_stats(players, side)
    assert stats.size == len(mine)
    assert stats.kills == sum(p["kills"] for p in mine)
    assert stats.deaths == sum(p["deaths"] for p in mine)
    assert stats.score.combat == sum(p["combat_score"] for p in mine)
    assert sum(s.kills for s in squad_stats(players, side).values()) == stats.kills
