from lamacast.analysis import Spawn, SpawnKind, track_spawns
from lamacast.model import Frame, GameMode, Player, Position, Session, Side

A, X = Side.ALLIES, Side.AXIS
SECOND = 1000


def at(player_id: str, side: Side, x: int, y: int, unit: str = "ABLE") -> Player:
    return Player(player_id, player_id, side, unit=unit, position=Position(x, y, 0))


def off(player_id: str, side: Side = A, unit: str = "ABLE") -> Player:
    return Player(player_id, player_id, side, unit=unit)


def frame(t: int, *players: Player, map_name: str = "foy_warfare") -> Frame:
    return Frame.build(t, Session("s", map_name, GameMode.WARFARE), players)


def run(*frames: Frame) -> tuple[Spawn, ...]:
    spawns: tuple[Spawn, ...] = ()
    previous = None
    for current in frames:
        spawns = track_spawns(spawns, previous, current)
        previous = current
    return spawns


def test_a_player_stepping_onto_the_map_makes_an_outpost() -> None:
    (spawn,) = run(frame(0, off("a")), frame(SECOND, at("a", A, 1000, 2000)))
    assert (spawn.x, spawn.y, spawn.side) == (1000, 2000, A)
    assert spawn.kind is SpawnKind.OUTPOST
    assert spawn.unit == "ABLE"


def test_first_frame_and_newcomers_are_not_spawns() -> None:
    assert run(frame(0, at("a", A, 0, 5))) == ()
    assert run(frame(0), frame(SECOND, at("a", A, 0, 5))) == ()


def test_players_who_stay_on_the_map_do_not_spawn() -> None:
    assert run(frame(0, at("a", A, 0, 5)), frame(SECOND, at("a", A, 100, 5))) == ()


def test_two_squads_at_one_place_make_a_garrison() -> None:
    spawns = run(
        frame(0, off("a", unit="ABLE"), off("b", unit="BAKER")),
        frame(SECOND, at("a", A, 0, 5, "ABLE"), off("b", unit="BAKER")),
        frame(2 * SECOND, at("a", A, 0, 5, "ABLE"), at("b", A, 500, 5, "BAKER")),
    )
    (garrison,) = spawns
    assert garrison.kind is SpawnKind.GARRISON
    assert garrison.units == {"ABLE", "BAKER"}
    assert garrison.count == 2


def test_nearby_spawns_are_averaged_and_far_ones_are_separate() -> None:
    near = run(
        frame(0, off("a"), off("b")),
        frame(SECOND, at("a", A, 0, 5), off("b")),
        frame(2 * SECOND, at("a", A, 0, 5), at("b", A, 2000, 5)),
    )
    assert [(s.x, s.count) for s in near] == [(1000, 2)]
    far = run(
        frame(0, off("a", unit="ABLE"), off("b", unit="BAKER")),
        frame(SECOND, at("a", A, 0, 5, "ABLE"), off("b", unit="BAKER")),
        frame(2 * SECOND, at("a", A, 0, 5, "ABLE"), at("b", A, 4000, 5, "BAKER")),
    )
    assert len(far) == 2


def test_spawns_of_the_two_sides_do_not_merge() -> None:
    spawns = run(
        frame(0, off("a"), off("x", X)),
        frame(SECOND, at("a", A, 0, 5), at("x", X, 2000, 5)),
    )
    assert {s.side for s in spawns} == {A, X}


def test_an_enemy_close_by_destroys_an_outpost() -> None:
    made = frame(SECOND, at("a", A, 0, 5))
    base = (frame(0, off("a")), made)
    assert len(run(*base, frame(2 * SECOND, at("a", A, 0, 5), at("x", X, 900, 5)))) == 0
    assert len(run(*base, frame(2 * SECOND, at("a", A, 0, 5), at("x", X, 1100, 5)))) == 1


def test_a_garrison_is_tougher_than_an_outpost() -> None:
    garrison = (
        frame(0, off("a", unit="ABLE"), off("b", unit="BAKER")),
        frame(SECOND, at("a", A, 0, 5, "ABLE"), off("b", unit="BAKER")),
        frame(2 * SECOND, at("a", A, 0, 5, "ABLE"), at("b", A, 0, 5, "BAKER")),
    )
    assert len(run(*garrison, frame(3 * SECOND, at("x", X, 700, 5)))) == 1
    assert len(run(*garrison, frame(3 * SECOND, at("x", X, 400, 5)))) == 0


def test_friends_and_sideless_players_destroy_nothing() -> None:
    base = (frame(0, off("a")), frame(SECOND, at("a", A, 0, 5)))
    assert len(run(*base, frame(2 * SECOND, at("b", A, 100, 5)))) == 1
    assert len(run(*base, frame(2 * SECOND, at("n", Side.NONE, 100, 5)))) == 1


def test_sideless_players_do_not_spawn() -> None:
    assert run(frame(0, off("n", Side.NONE)), frame(SECOND, at("n", Side.NONE, 0, 5))) == ()


def test_unused_spawns_fade_after_their_lifetime() -> None:
    outpost = (frame(0, off("a")), frame(SECOND, at("a", A, 0, 5)))
    assert len(run(*outpost, frame(SECOND + 179_000))) == 1
    assert len(run(*outpost, frame(SECOND + 180_000))) == 0


def test_garrisons_live_longer() -> None:
    garrison = (
        frame(0, off("a", unit="ABLE"), off("b", unit="BAKER")),
        frame(SECOND, at("a", A, 0, 5, "ABLE"), off("b", unit="BAKER")),
        frame(2 * SECOND, at("a", A, 0, 5, "ABLE"), at("b", A, 0, 5, "BAKER")),
    )
    assert len(run(*garrison, frame(2 * SECOND + 299_000))) == 1
    assert len(run(*garrison, frame(2 * SECOND + 300_000))) == 0


def test_using_a_spawn_again_keeps_it_alive() -> None:
    spawns = run(
        frame(0, off("a")),
        frame(SECOND, at("a", A, 0, 5)),
        frame(2 * SECOND, off("a")),
        frame(150_000, at("a", A, 0, 5)),
        frame(300_000),
    )
    assert len(spawns) == 1


def test_a_squad_keeps_only_its_newest_outpost() -> None:
    spawns = run(
        frame(0, off("a")),
        frame(SECOND, at("a", A, 0, 5)),
        frame(2 * SECOND, off("a")),
        frame(3 * SECOND, at("a", A, 50_000, 5)),
    )
    assert [s.x for s in spawns] == [50_000]


def test_squads_with_no_name_keep_all_their_outposts() -> None:
    spawns = run(
        frame(0, off("a", unit="")),
        frame(SECOND, at("a", A, 0, 5, "")),
        frame(2 * SECOND, off("a", unit="")),
        frame(3 * SECOND, at("a", A, 50_000, 5, "")),
    )
    assert len(spawns) == 2


def test_a_new_map_forgets_the_old_spawns() -> None:
    first = frame(SECOND, at("a", A, 0, 5))
    spawns = track_spawns((), frame(0, off("a")), first)
    assert len(spawns) == 1
    assert track_spawns(spawns, first, frame(2 * SECOND, map_name="kharkov_warfare")) == ()


def test_tracking_does_not_change_what_it_was_given() -> None:
    first = frame(SECOND, at("a", A, 0, 5))
    spawns = track_spawns((), frame(0, off("a")), first)
    snapshot = tuple(spawns)
    track_spawns(spawns, first, frame(2 * SECOND, at("a", A, 0, 5), at("x", X, 10, 5)))
    assert spawns == snapshot
