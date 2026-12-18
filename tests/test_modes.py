import pytest

from lamacast.analysis import ScoreKind, locate, match_view
from lamacast.catalog import Layer, load_catalog
from lamacast.model import Frame, GameMode, Morale, Player, Position, Session, Side

catalog = load_catalog()
MODES = [GameMode.WARFARE, GameMode.OFFENSIVE, GameMode.SKIRMISH, GameMode.CONQUEST]


def of_mode(mode: GameMode) -> list[Layer]:
    return [layer for layer in catalog.layers if layer.mode is mode]


def session_of(layer: Layer, **fields: object) -> Session:
    return Session("s", layer.id, layer.mode, **fields)  # type: ignore[arg-type]


def at_point(layer: Layer, row: int, side: Side, count: int) -> list[Player]:
    point = layer.layout.sectors[row][0]
    return [
        Player(f"{side.value}{i}", "p", side, position=Position(point.x + i, point.y, point.z))
        for i in range(count)
    ]


@pytest.mark.parametrize("mode", MODES)
def test_every_mode_has_layers_and_every_layer_has_a_known_map(mode: GameMode) -> None:
    layers = of_mode(mode)
    assert layers
    for layer in layers:
        assert locate(session_of(layer), catalog) is not None, layer.id


def test_a_layer_is_found_by_its_id_in_any_case() -> None:
    layer = of_mode(GameMode.OFFENSIVE)[-1]
    for name in (layer.id, layer.id.lower(), layer.id.upper()):
        found = locate(Session("s", name, GameMode.OFFENSIVE), catalog)
        assert found is not None
        assert found[0].id == layer.id


def test_an_unknown_map_gives_an_empty_view_that_still_shows_the_score() -> None:
    frame = Frame.build(
        0, Session("s", "nowhere", GameMode.WARFARE, allied_score=3, axis_score=2), []
    )
    view = match_view(frame, catalog)
    assert view.layer is None
    assert view.points == ()
    assert (view.scoreboard.allies, view.scoreboard.axis) == (3, 2)


@pytest.mark.parametrize("layer", of_mode(GameMode.WARFARE), ids=lambda layer: layer.id)
def test_warfare_shows_three_points_of_each_open_row(layer: Layer) -> None:
    view = match_view(Frame.build(0, session_of(layer, allied_score=2, axis_score=2), []), catalog)
    assert view.scoreboard.kind is ScoreKind.SCORE
    assert len(view.state.contested) == 1
    assert len(view.points) == 3
    assert {p.row for p in view.points} == set(view.state.contested)


@pytest.mark.parametrize("layer", of_mode(GameMode.WARFARE)[:3], ids=lambda layer: layer.id)
def test_warfare_with_two_open_rows_shows_six_points(layer: Layer) -> None:
    view = match_view(Frame.build(0, session_of(layer, allied_score=2, axis_score=3), []), catalog)
    assert len(view.points) == 6


@pytest.mark.parametrize("layer", of_mode(GameMode.WARFARE)[:3], ids=lambda layer: layer.id)
def test_a_decided_warfare_match_has_no_points_in_play(layer: Layer) -> None:
    view = match_view(Frame.build(0, session_of(layer, allied_score=5, axis_score=0), []), catalog)
    assert view.points == ()


@pytest.mark.parametrize("layer", of_mode(GameMode.OFFENSIVE), ids=lambda layer: layer.id)
def test_offensive_shows_the_next_row_for_the_attacker(layer: Layer) -> None:
    score = {"allied_score": 2} if layer.attacker is Side.ALLIES else {"axis_score": 2}
    view = match_view(Frame.build(0, session_of(layer, **score), []), catalog)
    assert len(view.state.contested) == 1
    assert len(view.points) == 3
    owners = [side for side in view.state.owners if side is layer.attacker]
    assert len(owners) == 2


@pytest.mark.parametrize("layer", of_mode(GameMode.OFFENSIVE)[:4], ids=lambda layer: layer.id)
def test_offensive_won_by_the_attacker_has_nothing_left_to_take(layer: Layer) -> None:
    score = {"allied_score": 5} if layer.attacker is Side.ALLIES else {"axis_score": 5}
    view = match_view(Frame.build(0, session_of(layer, **score), []), catalog)
    assert view.points == ()
    assert set(view.state.owners) == {layer.attacker}


@pytest.mark.parametrize("layer", of_mode(GameMode.SKIRMISH), ids=lambda layer: layer.id)
def test_skirmish_has_the_one_point_in_the_middle(layer: Layer) -> None:
    view = match_view(Frame.build(0, session_of(layer), at_point(layer, 2, Side.AXIS, 2)), catalog)
    (point,) = view.points
    assert point.row == 2
    assert (point.presence.axis, point.holder) == (2, Side.AXIS)
    assert view.scoreboard.kind is ScoreKind.SCORE


@pytest.mark.parametrize("layer", of_mode(GameMode.CONQUEST), ids=lambda layer: layer.id)
def test_conquest_shows_all_five_points_and_morale(layer: Layer) -> None:
    session = session_of(layer, morale=Morale(100, 80, 55))
    view = match_view(Frame.build(0, session, at_point(layer, 1, Side.ALLIES, 3)), catalog)
    assert len(view.points) == 5
    assert view.scoreboard.kind is ScoreKind.MORALE
    assert (view.scoreboard.allies, view.scoreboard.axis, view.scoreboard.initial) == (80, 55, 100)
    held = [p for p in view.points if p.holder is Side.ALLIES]
    assert [p.row for p in held] == [1]


def test_conquest_without_morale_falls_back_to_the_score() -> None:
    layer = of_mode(GameMode.CONQUEST)[0]
    view = match_view(Frame.build(0, session_of(layer, allied_score=1), []), catalog)
    assert view.scoreboard.kind is ScoreKind.SCORE


@pytest.mark.parametrize("mode", MODES)
def test_the_layer_decides_the_mode_not_the_server_text(mode: GameMode) -> None:
    layer = of_mode(mode)[0]
    session = Session("s", layer.id, GameMode.UNKNOWN)
    assert match_view(Frame.build(0, session, []), catalog).layer == layer
