import pytest

from lamacast.analysis import (
    CaptureState,
    Presence,
    allies_at_low_end,
    busiest_point,
    candidate_points,
    capture_state,
    consensus_low_end,
    detect_low_end_side,
    fixed_state,
    holder_by_presence,
    in_zone,
    offensive_state,
    presence_at,
    presence_over,
    side_at_low_end,
    warfare_state,
)
from lamacast.catalog import GameMap, Layer, Objective, load_catalog
from lamacast.model import Frame, GameMode, Player, Position, Session, Side

catalog = load_catalog()
A, X, N = Side.ALLIES, Side.AXIS, Side.NONE


def a_map(orientation: str, direction: str) -> GameMap:
    return GameMap("m", "M", "M", "M", "M", "US", "GER", orientation, direction)


def layer_of(mode: GameMode, *, attacker: Side | None = None) -> Layer:
    return next(
        layer
        for layer in catalog.layers
        if layer.mode is mode and layer.attacker is attacker and layer.id.islower()
    )


def player(player_id: str, side: Side, x: int, y: int, z: int = 0) -> Player:
    return Player(player_id, player_id, side, position=Position(x, y, z))


def frame(t: int, *players: Player, mode: GameMode = GameMode.WARFARE) -> Frame:
    return Frame.build(t, Session("s", "m", mode), players)


def crowd(point: Objective, side: Side, count: int, prefix: str) -> list[Player]:
    return [player(f"{prefix}{i}", side, point.x + i, point.y, point.z) for i in range(count)]


# --- sides -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("orientation", "direction", "low"),
    [
        ("horizontal", "left to right", A),
        ("horizontal", "right to left", X),
        ("vertical", "top to bottom", A),
        ("vertical", "bottom to top", X),
    ],
)
def test_side_at_low_end_in_every_orientation(orientation: str, direction: str, low: Side) -> None:
    game_map = a_map(orientation, direction)
    assert side_at_low_end(game_map) is low
    assert allies_at_low_end(game_map) == (low is A)


@pytest.mark.parametrize("layer", catalog.layers, ids=lambda layer: layer.id)
def test_rows_grow_with_the_coordinate_of_the_map_axis(layer: Layer) -> None:
    vertical = (game_map := catalog.game_map(layer.map_id)) and game_map.orientation == "vertical"
    centres = [
        sum(p.y if vertical else p.x for p in points) / len(points)
        for points in layer.layout.sectors
        if points
    ]
    assert centres == sorted(centres)


def test_catalog_agrees_with_where_players_really_stood() -> None:
    # Positions of kharkov (vertical, allies "top to bottom") and utahbeach (horizontal,
    # allies "right to left") taken from live matches: the allies were at the low end of the
    # first and at the high end of the second.
    kharkov = catalog.game_map("kharkov")
    utah = catalog.game_map("utahbeach")
    assert kharkov is not None
    assert utah is not None
    assert side_at_low_end(kharkov) is A
    assert side_at_low_end(utah) is X


def test_detect_low_end_on_a_vertical_map() -> None:
    players = [player("a", A, 0, -30000), player("b", A, 0, -20000), player("c", X, 0, 40000)]
    assert detect_low_end_side(players, vertical=True) is A
    assert detect_low_end_side([player("a", A, 10, 0), player("c", X, -10, 0)], vertical=False) is X


def test_detect_needs_both_sides_and_positions() -> None:
    assert detect_low_end_side([player("a", A, 0, 0)], vertical=True) is None
    off_map = Player("c", "c", X)
    assert detect_low_end_side([player("a", A, 0, 0), off_map], vertical=True) is None


@pytest.mark.parametrize(
    ("votes", "result"),
    [
        ([], None),
        ([None, None], None),
        ([A], A),
        ([X, X, A], X),
        ([A, X], None),
        ([A] * 5, A),
        ([A] * 4 + [X], None),
        ([X] * 5, X),
        ([A] * 12 + [X] * 3, A),
        ([X] * 13 + [A] * 2, X),
        ([A] * 11 + [X] * 4, None),
    ],
)
def test_consensus_low_end(votes: list[Side | None], result: Side | None) -> None:
    assert consensus_low_end(votes) is result


# --- warfare ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("scores", "contested", "owners"),
    [
        ((2, 2), (2,), [A, A, N, X, X]),
        ((2, 3), (1, 2), [A, A, X, X, X]),
        ((3, 2), (2, 3), [A, A, A, X, X]),
        ((1, 4), (0, 1), [A, X, X, X, X]),
        ((4, 1), (3, 4), [A, A, A, A, X]),
        ((1, 3), (1,), [A, N, X, X, X]),
        ((5, 0), (), [A, A, A, A, A]),
        ((0, 5), (), [X, X, X, X, X]),
    ],
)
def test_warfare_with_allies_at_the_low_end(
    scores: tuple[int, int], contested: tuple[int, ...], owners: list[Side]
) -> None:
    state = warfare_state(*scores, allies_low=True)
    assert state == CaptureState(contested, tuple(owners))


def test_warfare_mirrors_when_the_axis_holds_the_low_end() -> None:
    low = warfare_state(2, 3, allies_low=True)
    high = warfare_state(2, 3, allies_low=False)
    assert high.contested == (3, 2)
    assert high.owners == tuple(reversed(low.owners))


@pytest.mark.parametrize("scores", [(0, 0), (1, 1), (5, 5), (6, 0), (-1, 5), (3, 3)])
def test_warfare_scores_that_make_no_sense_say_nothing(scores: tuple[int, int]) -> None:
    assert warfare_state(*scores, allies_low=True) == CaptureState((), (N,) * 5)


# --- offensive -------------------------------------------------------------------------


def with_score(allied: int, axis: int) -> Session:
    return Session("s", "m", GameMode.OFFENSIVE, allied_score=allied, axis_score=axis)


@pytest.mark.parametrize(
    ("taken", "contested", "owners"),
    [
        (0, (0,), [X, X, X, X, X]),
        (2, (2,), [A, A, X, X, X]),
        (4, (4,), [A, A, A, A, X]),
        (5, (), [A, A, A, A, A]),
    ],
)
def test_offensive_allied_attack_from_the_low_end(
    taken: int, contested: tuple[int, ...], owners: list[Side]
) -> None:
    state = offensive_state(A, with_score(taken, 0), allies_low=True)
    assert state == CaptureState(contested, tuple(owners))


def test_offensive_attacker_starts_at_its_own_edge() -> None:
    state = offensive_state(X, with_score(0, 1), allies_low=True)
    assert state.contested == (3,)
    assert state.owners == (A, A, A, A, X)
    state = offensive_state(X, with_score(0, 1), allies_low=False)
    assert state.contested == (1,)
    assert state.owners == (X, A, A, A, A)


def test_offensive_without_an_attacker_says_nothing() -> None:
    assert offensive_state(None, with_score(2, 1), allies_low=True).contested == ()


# --- skirmish and conquest -------------------------------------------------------------


def test_skirmish_has_one_point_in_play() -> None:
    layer = layer_of(GameMode.SKIRMISH)
    state = fixed_state(layer)
    assert len(state.contested) == 1
    assert len(candidate_points(layer, state)) == 1


def test_conquest_has_five_points_in_play_at_once() -> None:
    layer = layer_of(GameMode.CONQUEST)
    state = fixed_state(layer)
    assert state.contested == (1, 2, 3)
    assert len(candidate_points(layer, state)) == 5


@pytest.mark.parametrize("layer", catalog.layers, ids=lambda layer: layer.id)
def test_capture_state_of_every_layer(layer: Layer) -> None:
    game_map = catalog.game_map(layer.map_id)
    assert game_map is not None
    session = Session("s", layer.id, layer.mode, allied_score=2, axis_score=2)
    state = capture_state(layer, game_map, session)
    assert len(state.owners) == 5
    assert all(0 <= row < 5 for row in state.contested)
    for point_row in state.contested:
        assert layer.layout.sectors[point_row], layer.id
    assert state.contested or layer.mode is GameMode.OFFENSIVE


@pytest.mark.parametrize("mode", [GameMode.WARFARE, GameMode.OFFENSIVE])
def test_a_contested_row_offers_three_candidates(mode: GameMode) -> None:
    layer = next(layer for layer in catalog.layers if layer.mode is mode)
    state = CaptureState((2,), (N,) * 5)
    assert len(candidate_points(layer, state)) == 3


# --- zones -----------------------------------------------------------------------------

POINT = Objective("P", "Point", 1000, 2000, 100, 500)


def test_zone_is_a_sphere_and_includes_its_edge() -> None:
    assert in_zone(Position(1000, 2000, 100), POINT)
    assert in_zone(Position(1500, 2000, 100), POINT)
    assert not in_zone(Position(1501, 2000, 100), POINT)
    assert not in_zone(Position(1000, 2000, 700), POINT)


def test_presence_counts_sides_and_ignores_the_rest() -> None:
    players = [
        player("a1", A, 1000, 2000, 100),
        player("a2", A, 1100, 2000, 100),
        player("x1", X, 900, 2000, 100),
        player("far", X, 9000, 2000, 100),
        Player("off", "off", X),
        player("nobody", N, 1000, 2000, 100),
    ]
    assert presence_at(POINT, players) == Presence(allies=2, axis=1)


def test_presence_over_a_window_sums_frames() -> None:
    other = Objective("Q", "Other", 9000, 9000, 0, 500)
    frames = [
        frame(0, player("a", A, 1000, 2000, 100)),
        frame(1000, player("a", A, 1000, 2000, 100), player("x", X, 9000, 9000, 0)),
    ]
    total = presence_over([POINT, other], frames)
    assert total == {"P": Presence(2, 0), "Q": Presence(0, 1)}


@pytest.mark.parametrize(
    ("presence", "winner"),
    [
        ({"a": Presence(5, 0), "b": Presence(1, 1), "c": Presence()}, "a"),
        ({"a": Presence(), "b": Presence()}, None),
        ({"a": Presence(3, 0), "b": Presence(0, 3)}, None),
        ({}, None),
        ({"only": Presence(0, 1)}, "only"),
    ],
)
def test_busiest_point(presence: dict[str, Presence], winner: str | None) -> None:
    assert busiest_point(presence) == winner


def test_holder_by_presence() -> None:
    assert holder_by_presence(Presence(3, 1)) is A
    assert holder_by_presence(Presence(1, 3)) is X
    assert holder_by_presence(Presence(2, 2)) is N
    assert holder_by_presence(Presence()) is N


# --- the whole picture, in every mode ---------------------------------------------------


def test_warfare_capture_finds_the_point_that_was_fought_over() -> None:
    layer = catalog.layer("kharkov_warfare")
    game_map = catalog.game_map("kharkov")
    assert layer is not None
    assert game_map is not None
    state = capture_state(
        layer, game_map, Session("s", layer.id, GameMode.WARFARE, allied_score=1, axis_score=4)
    )
    assert state.contested == (0, 1)
    candidates = candidate_points(layer, state)
    target = next(p for p in candidates if p.name == "Lumber Works")
    decoy = next(p for p in candidates if p is not target)
    window = [
        frame(
            t * 1000, *crowd(target, X, 6, "x"), *crowd(target, A, 1, "a"), *crowd(decoy, A, 1, "d")
        )
        for t in range(3)
    ]
    assert busiest_point(presence_over(candidates, window)) == target.id


def test_offensive_capture_finds_the_point_in_the_row_being_attacked() -> None:
    layer = layer_of(GameMode.OFFENSIVE, attacker=A)
    game_map = catalog.game_map(layer.map_id)
    assert game_map is not None
    state = capture_state(
        layer, game_map, Session("s", layer.id, GameMode.OFFENSIVE, allied_score=1, axis_score=0)
    )
    candidates = candidate_points(layer, state)
    assert len(candidates) == 3
    target = candidates[1]
    window = [frame(0, *crowd(target, A, 4, "a"), *crowd(target, X, 1, "x"))]
    assert busiest_point(presence_over(candidates, window)) == target.id


def test_skirmish_point_is_held_by_whoever_stands_on_it() -> None:
    layer = layer_of(GameMode.SKIRMISH)
    game_map = catalog.game_map(layer.map_id)
    assert game_map is not None
    state = capture_state(layer, game_map, Session("s", layer.id, GameMode.SKIRMISH))
    (point,) = candidate_points(layer, state)
    players = [*crowd(point, X, 3, "x"), *crowd(point, A, 1, "a")]
    assert holder_by_presence(presence_at(point, players)) is X


def test_conquest_points_are_held_independently() -> None:
    layer = layer_of(GameMode.CONQUEST)
    game_map = catalog.game_map(layer.map_id)
    assert game_map is not None
    state = capture_state(layer, game_map, Session("s", layer.id, GameMode.CONQUEST))
    points = candidate_points(layer, state)
    players = [
        *crowd(points[0], A, 2, "a"),
        *crowd(points[1], X, 2, "x"),
        *crowd(points[3], A, 1, "b"),
    ]
    players += crowd(points[3], X, 1, "y")
    holders = [holder_by_presence(presence_at(point, players)) for point in points]
    assert holders == [A, X, N, N, N]
