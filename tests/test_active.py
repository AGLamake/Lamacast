from collections.abc import Iterator

from lamacast.analysis import build_active_timeline
from lamacast.analysis.active import UNKNOWN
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


def taking(start: int, *players: Player, seconds: int = 40) -> Iterator[Frame]:
    """The players stand still until the axis takes the middle row."""
    for second in range(start, start + seconds):
        yield frame(second, (2, 2), *players)
    yield frame(start + seconds, (2, 3), *players)


def test_a_capture_tells_the_point_for_the_whole_match() -> None:
    timeline = build_active_timeline(taking(0, on(SECOND, X, "a"), on(FIRST, A, "b")))
    assert timeline.at(0) == timeline.at(90_000) == (None, None, SECOND.id, None, None)


def test_of_two_points_led_by_the_new_owner_the_stronger_lead_wins() -> None:
    crowd = [on(SECOND, X, "a"), on(SECOND, X, "b"), on(SECOND, X, "c"), on(THIRD, X, "d")]
    assert build_active_timeline(taking(0, *crowd)).at(0)[2] == SECOND.id


def test_an_even_lead_on_two_points_leaves_the_row_unknown() -> None:
    even = [on(SECOND, X, "a"), on(THIRD, X, "b")]
    assert build_active_timeline(taking(0, *even)).at(0) == UNKNOWN


def test_the_squares_around_a_point_count_for_a_third_of_its_zone() -> None:
    near = [beside(THIRD, X, name) for name in "abcd"]
    assert build_active_timeline(taking(0, on(SECOND, X, "z"), *near[:1])).at(0)[2] is None
    long = taking(0, on(SECOND, X, "z"), *near, seconds=120)
    assert build_active_timeline(long).at(0)[2] == THIRD.id


def test_a_long_lead_outweighs_the_last_seconds() -> None:
    held = [frame(s, (2, 2), on(FIRST, X, "a"), on(FIRST, X, "b")) for s in range(80)]
    frames = [*held, *taking(80, on(SECOND, X, "a"), on(SECOND, X, "b"), seconds=30)]
    assert build_active_timeline(frames).at(0)[2] == FIRST.id


def test_nobody_or_a_short_visit_is_not_enough() -> None:
    assert build_active_timeline(taking(0)).at(0) == UNKNOWN
    assert build_active_timeline(taking(0, on(SECOND, X, "a"), seconds=12)).at(0) == UNKNOWN


def test_a_new_match_on_the_same_map_starts_over() -> None:
    frames = [*taking(0, on(FIRST, X, "a")), *taking(100, on(THIRD, X, "a"))]
    timeline = build_active_timeline(frames)
    assert timeline.at(99_000)[2] == FIRST.id
    assert timeline.at(100_000)[2] == THIRD.id


def test_captures_that_disagree_equally_leave_the_row_unknown() -> None:
    back = [frame(s, (2, 3), on(THIRD, A, "b")) for s in range(41, 80)]
    frames = [*taking(0, on(FIRST, X, "a")), *back, frame(80, (3, 2), on(THIRD, A, "b"))]
    assert build_active_timeline(frames).at(0) == UNKNOWN


def test_captures_add_up() -> None:
    back = [frame(s, (2, 3), on(THIRD, A, "b"), on(THIRD, A, "c")) for s in range(41, 121)]
    end = frame(121, (3, 2), on(THIRD, A, "b"))
    assert build_active_timeline([*taking(0, on(FIRST, X, "a")), *back, end]).at(0)[2] == THIRD.id


def test_an_unknown_map_has_no_active_points() -> None:
    assert build_active_timeline([frame(0, (2, 2), name="nowhere")]).at(0) == UNKNOWN
