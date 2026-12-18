from lamacast.analysis import SpawnKind, SpawnTimeline, SpawnTracker, build_spawn_timeline
from lamacast.model import Frame, GameMode, Player, Position, Session, Side

A, X = Side.ALLIES, Side.AXIS
SECOND = 1000
MINUTE = 60 * SECOND


def at(player_id: str, side: Side, x: int, y: int, unit: str = "ABLE") -> Player:
    return Player(player_id, player_id, side, unit=unit, position=Position(x, y, 0))


def off(player_id: str, side: Side = A, unit: str = "ABLE") -> Player:
    return Player(player_id, player_id, side, unit=unit)


def frame(t: int, *players: Player, map_name: str = "foy_warfare") -> Frame:
    return Frame.build(t, Session("s", map_name, GameMode.WARFARE), players)


def spawn_at(
    t: int, x: int = 1000, y: int = 2000, unit: str = "ABLE", who: str = "a"
) -> list[Frame]:
    """Two frames: the player is off the map, then appears at (x, y)."""
    return [
        frame(t - SECOND, off(who, unit=unit)),
        frame(t, at(who, A, x, y, unit)),
    ]


def timeline(*frames: Frame) -> SpawnTimeline:
    return build_spawn_timeline(frames)


def test_a_player_stepping_onto_the_map_makes_an_outpost() -> None:
    (spawn,) = timeline(*spawn_at(SECOND)).at(SECOND)
    assert (spawn.x, spawn.y, spawn.side) == (1000, 2000, A)
    assert spawn.kind is SpawnKind.OUTPOST
    assert spawn.unit == "ABLE"


def test_nothing_before_the_first_use() -> None:
    assert timeline(*spawn_at(10 * SECOND)).at(5 * SECOND) == ()


def test_first_frame_and_newcomers_are_not_spawns() -> None:
    assert timeline(frame(0, at("a", A, 0, 5))).points == ()
    assert timeline(frame(0), frame(SECOND, at("a", A, 0, 5))).points == ()


def test_players_who_stay_on_the_map_do_not_spawn() -> None:
    frames = [frame(0, at("a", A, 0, 5)), frame(SECOND, at("a", A, 100, 5))]
    assert timeline(*frames).points == ()


def test_players_without_a_side_do_not_spawn() -> None:
    frames = [frame(0, off("a", Side.NONE)), frame(SECOND, at("a", Side.NONE, 0, 5))]
    assert timeline(*frames).points == ()


def test_two_squads_at_one_place_make_a_garrison() -> None:
    frames = spawn_at(SECOND, 0, 5, "ABLE", "a") + spawn_at(30 * SECOND, 500, 5, "BAKER", "b")
    (garrison,) = timeline(*frames).at(30 * SECOND)
    assert garrison.kind is SpawnKind.GARRISON
    assert garrison.units == {"ABLE", "BAKER"}
    assert garrison.count == 2


def test_squads_far_apart_in_time_do_not_make_a_garrison() -> None:
    frames = spawn_at(SECOND, 0, 5, "ABLE", "a") + spawn_at(20 * MINUTE, 0, 5, "BAKER", "b")
    spawns = timeline(*frames).at(20 * MINUTE)
    assert [s.kind for s in spawns] == [SpawnKind.OUTPOST]
    assert spawns[0].unit == "BAKER"


def test_nearby_spawns_are_averaged_and_far_ones_are_separate() -> None:
    near = timeline(*spawn_at(SECOND, 0, 0), *spawn_at(20 * SECOND, 1000, 0)).at(20 * SECOND)
    assert [(s.x, s.y) for s in near] == [(500, 0)]
    far = timeline(*spawn_at(SECOND, 0, 0), *spawn_at(20 * SECOND, 9000, 0, "BAKER", "b")).at(
        20 * SECOND
    )
    assert len(far) == 2


def test_the_position_is_the_same_whenever_you_ask() -> None:
    result = timeline(*spawn_at(SECOND, 0, 0), *spawn_at(20 * SECOND, 1000, 0))
    early, late = result.at(SECOND)[0], result.at(20 * SECOND)[0]
    assert (early.x, late.x) == (500, 500)


def test_an_outpost_fades_after_its_tail() -> None:
    result = timeline(*spawn_at(SECOND))
    assert result.at(SECOND + 170 * SECOND)
    assert result.at(SECOND + 200 * SECOND) == ()


def test_a_garrison_outlives_a_long_quiet_spell() -> None:
    frames = spawn_at(SECOND, 0, 5, "ABLE", "a") + spawn_at(20 * SECOND, 0, 5, "BAKER", "b")
    result = timeline(*frames)
    assert result.at(6 * MINUTE)
    assert result.at(10 * MINUTE) == ()


def test_reuse_after_a_long_quiet_spell_is_still_the_same_garrison() -> None:
    frames = (
        spawn_at(SECOND, 0, 5, "ABLE", "a")
        + spawn_at(20 * SECOND, 0, 5, "BAKER", "b")
        + spawn_at(25 * MINUTE, 0, 5, "ABLE", "a")
    )
    result = timeline(*frames)
    assert len(result.points) == 1
    assert result.at(20 * MINUTE)  # shown during the silence, not only after the next use


def test_a_squad_has_one_outpost() -> None:
    frames = spawn_at(SECOND, 0, 0) + spawn_at(30 * SECOND, 20000, 0)
    result = timeline(*frames)
    assert [(s.x, s.y) for s in result.at(SECOND)] == [(0, 0)]
    assert [(s.x, s.y) for s in result.at(30 * SECOND)] == [(20000, 0)]


def watch(point_side: Side, enemy_side: Side, seconds: int, *, friend: bool = False) -> list[Frame]:
    """A spawn at the origin followed by an enemy standing next to it."""
    frames = spawn_at(SECOND, 0, 0)
    for second in range(2, 2 + seconds):
        players = [at("e", enemy_side, 300, 0, "BAKER")]
        if friend:
            players.append(at("f", point_side, 200, 0, "CHARLIE"))
        frames.append(frame(second * SECOND, *players))
    return frames


def test_a_lone_enemy_staying_close_destroys_a_point() -> None:
    result = timeline(*watch(A, X, 6))
    assert result.at(2 * SECOND)
    assert result.at(8 * SECOND) == ()


def test_an_enemy_passing_by_does_not() -> None:
    assert timeline(*watch(A, X, 2)).at(3 * SECOND)


def test_an_enemy_next_to_defenders_does_not() -> None:
    assert timeline(*watch(A, X, 10, friend=True)).at(11 * SECOND)


def test_a_point_used_again_soon_after_was_not_destroyed() -> None:
    frames = watch(A, X, 6) + spawn_at(30 * SECOND, 0, 0)
    (point,) = timeline(*frames).points
    assert point.ended is None


def test_a_change_of_map_ends_every_point() -> None:
    frames = [*spawn_at(SECOND), frame(5 * SECOND, map_name="utahbeach_warfare")]
    result = timeline(*frames)
    assert result.at(4 * SECOND)
    assert result.at(5 * SECOND) == ()


def test_the_same_spot_on_the_next_map_is_a_new_point() -> None:
    frames = [*spawn_at(SECOND), frame(5 * SECOND, map_name="utahbeach_warfare")]
    frames += [
        frame(6 * SECOND, off("a"), map_name="utahbeach_warfare"),
        frame(7 * SECOND, at("a", A, 1000, 2000), map_name="utahbeach_warfare"),
    ]
    result = timeline(*frames)
    assert len(result.points) == 2
    assert result.at(7 * SECOND)[0].count == 1


def test_asking_in_any_order_gives_the_same_answer() -> None:
    frames = spawn_at(SECOND, 0, 0) + spawn_at(40 * SECOND, 0, 0, "BAKER", "b")
    result = timeline(*frames)
    times = [0, 5 * SECOND, 41 * SECOND, 100 * SECOND, 5 * MINUTE]
    forward = [result.at(t) for t in times]
    backward = [result.at(t) for t in reversed(times)][::-1]
    assert forward == backward


def test_a_live_tracker_matches_the_finished_timeline() -> None:
    frames = spawn_at(SECOND) + spawn_at(40 * SECOND, 0, 0, "BAKER", "b")
    tracker = SpawnTracker()
    for current in frames:
        tracker.feed(current)
    assert tracker.timeline() == timeline(*frames)


def test_time_going_back_starts_over() -> None:
    frames = [
        *spawn_at(100 * SECOND),
        frame(101 * SECOND),
        *spawn_at(2 * SECOND, 5000, 0, "BAKER", "b"),
    ]
    result = timeline(*frames)
    assert len(result.points) == 2
    assert result.at(2 * SECOND)[0].x == 5000
