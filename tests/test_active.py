from collections.abc import Iterator

from lamacast.analysis import build_active_timeline
from lamacast.analysis.active import CAPTURE, UNKNOWN, Gauge
from lamacast.catalog import Objective, load_catalog
from lamacast.model import Frame, GameMode, Player, Position, Session, Side

LAYER = "kharkov_warfare"
A, X = Side.ALLIES, Side.AXIS

layer = load_catalog().layer(LAYER)
assert layer is not None
FIRST, SECOND, THIRD = layer.layout.sectors[2]


def on(point: Objective, side: Side, name: str) -> Player:
    return Player(name, name, side, position=Position(point.x, point.y, point.z))


def beside(point: Objective, side: Side, name: str) -> Player:
    """Outside the circle, in the same four squares."""
    away = point.radius + 500
    x = point.x + (away if (point.x + 100_000) % 40_000 < 20_000 else -away)
    return Player(name, name, side, position=Position(x, point.y, point.z))


def frame(second: int, score: tuple[int, int], *players: Player, name: str = LAYER) -> Frame:
    session = Session("s", name, GameMode.WARFARE, allied_score=score[0], axis_score=score[1])
    return Frame.build(second * 1000, session, players)


def taking(start: int, *players: Player, seconds: int = 121) -> Iterator[Frame]:
    """The players stand still until the axis takes the middle row."""
    for second in range(start, start + seconds):
        yield frame(second, (2, 2), *players)
    yield frame(start + seconds, (2, 3), *players)


def gauge(owner: Side, *moves: tuple[int, int]) -> Gauge:
    """Moves are pairs of the allies' lead and the seconds it lasted."""
    result = Gauge(owner)
    for lead, seconds in moves:
        for _ in range(seconds):
            result.feed(lead, 1)
    return result


def test_a_gauge_fills_in_two_minutes_however_big_the_lead() -> None:
    assert gauge(Side.NONE, (1, CAPTURE)).error(A) == gauge(Side.NONE, (30, CAPTURE)).error(A) == 0
    assert gauge(Side.NONE, (30, 90)).error(A) == 30


def test_an_even_fight_pauses_the_gauge() -> None:
    assert gauge(X, (2, 60), (0, 300), (2, 60)).error(A) == 0


def test_the_other_side_drains_the_gauge_at_the_same_pace() -> None:
    held = gauge(X, (3, 80), (-1, 30))
    assert held.seconds == 50
    assert gauge(X, (3, 80), (-1, 30), (1, 70)).error(A) == 0


def test_a_drained_point_goes_back_to_what_it_was() -> None:
    owned = gauge(X, (3, 80), (-1, 200))
    assert (owned.seconds, owned.error()) == (0, 0)
    neutral = gauge(Side.NONE, (3, 80), (-1, 80 + CAPTURE))
    assert neutral.error(X) == 0


def test_a_full_gauge_without_a_capture_counts_against_the_point() -> None:
    assert gauge(X, (1, CAPTURE + 40)).error() == 40
    assert gauge(X, (1, CAPTURE + 40), (-1, 500)).error() == 40


def test_a_capture_tells_the_point_for_the_whole_match() -> None:
    timeline = build_active_timeline(taking(0, on(SECOND, X, "a"), on(FIRST, A, "b")))
    assert timeline.at(0) == timeline.at(200_000) == (None, None, SECOND.id, None, None)


def test_the_point_whose_gauge_has_just_filled_beats_a_bigger_crowd() -> None:
    late = [on(SECOND, X, name) for name in "abc"]
    frames = [*(frame(s, (2, 2), on(FIRST, X, "z")) for s in range(60))]
    frames += taking(60, on(FIRST, X, "z"), *late, seconds=61)
    assert build_active_timeline(frames).at(0)[2] == FIRST.id


def test_two_points_held_alike_leave_the_row_unknown() -> None:
    even = [on(SECOND, X, "a"), on(THIRD, X, "b"), on(THIRD, X, "c")]
    assert build_active_timeline(taking(0, *even)).at(0) == UNKNOWN


def test_nobody_on_the_points_leaves_the_row_unknown() -> None:
    assert build_active_timeline(taking(0)).at(0) == UNKNOWN


def test_the_squares_around_a_point_count_for_a_third_of_its_zone() -> None:
    near = [beside(SECOND, A, name) for name in "abc"]
    even = build_active_timeline(taking(0, on(SECOND, X, "z"), *near))
    ahead = build_active_timeline(taking(0, on(SECOND, X, "z"), *near[:2]))
    assert (even.at(0)[2], ahead.at(0)[2]) == (None, SECOND.id)


def test_points_held_for_long_without_a_capture_are_ruled_out() -> None:
    crowd = [on(FIRST, A, "a"), on(THIRD, X, "b")]
    frames = [frame(second, (2, 2), *crowd) for second in range(CAPTURE + 60)]
    assert build_active_timeline(frames[:CAPTURE]).at(0) == UNKNOWN
    assert build_active_timeline(frames).at(0)[2] == SECOND.id


def test_a_second_capture_settles_a_doubtful_first() -> None:
    both = [on(FIRST, X, "a"), on(THIRD, X, "b")]
    back = [frame(s, (2, 3), on(THIRD, A, "c")) for s in range(122, 242)]
    frames = [*taking(0, *both), *back, frame(242, (3, 2), on(THIRD, A, "c"))]
    assert build_active_timeline(frames).at(0)[2] == THIRD.id


def test_offensive_counts_only_the_zone_and_takes_a_minute() -> None:
    attack = load_catalog().layer("lakebalaton_offensiverus_day")
    assert attack is not None
    row = 4
    taken, crowded, _ = attack.layout.sectors[row]
    players = [on(taken, A, "a"), *(beside(crowded, A, name) for name in "bcd")]

    def at(second: int, score: int) -> Frame:
        session = Session("s", attack.id, GameMode.OFFENSIVE, allied_score=score)
        return Frame.build(second * 1000, session, players)

    frames = [*(at(second, 0) for second in range(61)), at(61, 1)]
    assert build_active_timeline(frames).at(0)[row] == taken.id


def test_a_new_match_on_the_same_map_starts_over() -> None:
    frames = [*taking(0, on(FIRST, X, "a")), *taking(200, on(THIRD, X, "a"))]
    timeline = build_active_timeline(frames)
    assert timeline.at(199_000)[2] == FIRST.id
    assert timeline.at(200_000)[2] == THIRD.id


def test_an_unknown_map_has_no_active_points() -> None:
    assert build_active_timeline([frame(0, (2, 2), name="nowhere")]).at(0) == UNKNOWN
