from lamacast.model import (
    Frame,
    GameMode,
    LevelUp,
    ObjectiveCaptured,
    Player,
    PlayerScore,
    RoleChange,
    Score,
    Session,
    Side,
    UnitCreated,
    UnitDisbanded,
    UnitSwitch,
)
from lamacast.sources.derive import derive_events


def player(pid: str, **over: object) -> Player:
    fields: dict[str, object] = {"side": Side.ALLIES, "role": "Rifleman", "level": 10}
    return Player(pid, f"P{pid}", **(fields | over))  # type: ignore[arg-type]


def frame(t: int, players: list[Player], **session: object) -> Frame:
    base: dict[str, object] = {"map_name": "foy_warfare", "mode": GameMode.WARFARE}
    return Frame.build(t, Session("S", **(base | session)), players)  # type: ignore[arg-type]


def test_the_first_frame_has_no_past_to_compare_with() -> None:
    assert derive_events(None, frame(0, [player("1")])) == []


def test_a_new_role_a_new_squad_and_a_level_are_found_for_the_same_player() -> None:
    before = frame(0, [player("1", unit="ABLE")])
    after = frame(1000, [player("1", unit="BAKER", role="Medic", level=11)])
    events = derive_events(before, after)
    kinds = {type(e) for e in events}
    assert {RoleChange, UnitSwitch, LevelUp} <= kinds
    role = next(e for e in events if isinstance(e, RoleChange))
    assert (role.old, role.new, role.t) == ("Rifleman", "Medic", 1000)
    switch = next(e for e in events if isinstance(e, UnitSwitch))
    assert (switch.old, switch.new) == ("ABLE", "BAKER")


def test_a_player_who_has_just_arrived_changes_nothing() -> None:
    events = derive_events(frame(0, []), frame(1000, [player("1", unit="ABLE")]))
    assert [e for e in events if not isinstance(e, UnitCreated)] == []


def test_squads_are_created_and_disbanded_per_side() -> None:
    before = frame(0, [player("1", unit="ABLE"), player("2", side=Side.AXIS, unit="ABLE")])
    after = frame(1000, [player("1", unit="BAKER"), player("2", side=Side.AXIS, unit="ABLE")])
    events = derive_events(before, after)
    created = [e for e in events if isinstance(e, UnitCreated)]
    gone = [e for e in events if isinstance(e, UnitDisbanded)]
    assert [(e.side, e.unit) for e in created] == [(Side.ALLIES, "BAKER")]
    assert [(e.side, e.unit) for e in gone] == [(Side.ALLIES, "ABLE")]


def test_a_player_without_a_squad_makes_no_squad() -> None:
    events = derive_events(frame(0, [player("1")]), frame(1000, [player("1", unit="")]))
    assert events == []


def test_a_point_taken_in_warfare_is_a_capture_by_the_side_whose_score_rose() -> None:
    before = frame(0, [], allied_score=2, axis_score=3)
    after = frame(1000, [], allied_score=2, axis_score=4)
    [captured] = derive_events(before, after)
    assert isinstance(captured, ObjectiveCaptured)
    assert (captured.side, captured.allied_score, captured.axis_score) == (Side.AXIS, 2, 4)


def test_a_point_that_only_fell_to_neutral_is_not_a_capture() -> None:
    assert derive_events(frame(0, [], allied_score=3), frame(1000, [], allied_score=2)) == []


def test_the_score_of_other_modes_is_not_a_capture() -> None:
    skirmish = {"mode": GameMode.SKIRMISH}
    assert (
        derive_events(frame(0, [], **skirmish), frame(1000, [], allied_score=1, **skirmish)) == []
    )


def test_a_player_who_left_gets_their_score_line() -> None:
    gone = player("1", score=Score(combat=10, support=5), kills=3, deaths=1)
    [event] = derive_events(frame(0, [gone, player("2")]), frame(1000, [player("2")]))
    assert isinstance(event, PlayerScore)
    assert (event.player.id, event.kills, event.deaths, event.score.support) == ("1", 3, 1, 5)


def test_a_new_map_ends_the_match_for_everyone_and_compares_nothing_else() -> None:
    before = frame(0, [player("1", unit="ABLE"), player("2")])
    after = frame(1000, [player("1", role="Medic")], map_name="smdm_warfare")
    events = derive_events(before, after)
    assert [type(e) for e in events] == [PlayerScore, PlayerScore]
