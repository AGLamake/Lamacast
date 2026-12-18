import json

import pytest

from lamacast.model import (
    AdminCam,
    AnyEvent,
    Ban,
    Chat,
    ChatChannel,
    Connect,
    Disconnect,
    Frame,
    GameMode,
    Kick,
    Kill,
    MatchEnd,
    MatchStart,
    Morale,
    Player,
    PlayerRef,
    Position,
    Score,
    Session,
    Side,
    TeamSwitch,
    event_from_dict,
    event_to_dict,
    frame_from_dict,
    frame_to_dict,
    player_from_dict,
    player_to_dict,
    session_from_dict,
    session_to_dict,
)

YATO = PlayerRef(id="76561198000000001", name="Yato", side=Side.ALLIES)
NEON = PlayerRef(id="76561198000000002", name="Doctor Neon", side=Side.AXIS)


def make_player(player_id: str = "1", **fields: object) -> Player:
    return Player(id=player_id, name="Yato", side=Side.ALLIES, **fields)  # type: ignore[arg-type]


def make_session(**fields: object) -> Session:
    base = {"server_name": "My server", "map_name": "foy_warfare", "mode": GameMode.WARFARE}
    return Session(**(base | fields))  # type: ignore[arg-type]


def through_json[T](data: T) -> T:
    return json.loads(json.dumps(data))  # type: ignore[no-any-return]


def test_player_round_trip() -> None:
    player = Player(
        id="76561198000000001",
        name="Yato",
        side=Side.ALLIES,
        faction="US",
        clan_tag="[AB]",
        unit="CHARLIE",
        role="Rifleman",
        loadout="Standard Issue",
        level=38,
        kills=4,
        deaths=1,
        team_kills=1,
        vehicles_destroyed=2,
        score=Score(combat=3, offense=1, defense=20, support=5),
        position=Position(2539, -4808, -171),
    )
    assert player_from_dict(through_json(player_to_dict(player))) == player


def test_player_off_the_map_has_no_position() -> None:
    player = make_player()
    data = player_to_dict(player)
    assert data["pos"] is None
    assert player_from_dict(through_json(data)).position is None


def test_player_without_side_stays_without_side() -> None:
    player = Player(id="2", name="Spectator", side=Side.NONE)
    assert player_from_dict(player_to_dict(player)).side is Side.NONE


def test_unknown_side_becomes_none() -> None:
    data = player_to_dict(make_player()) | {"side": "martians"}
    assert player_from_dict(data).side is Side.NONE


def test_player_without_id_is_rejected() -> None:
    data = player_to_dict(make_player())
    del data["id"]
    with pytest.raises(ValueError, match="player_from_dict"):
        player_from_dict(data)


@pytest.mark.parametrize("mode", [m for m in GameMode if m is not GameMode.UNKNOWN])
def test_session_round_trip_in_every_mode(mode: GameMode) -> None:
    session = make_session(
        mode=mode,
        allied_faction="US",
        axis_faction="GER",
        allied_score=3,
        axis_score=2,
        match_time=1200,
        remaining_time=4200,
        allied_players=40,
        axis_players=38,
        max_players=100,
        queue=2,
        max_queue=6,
    )
    assert session_from_dict(through_json(session_to_dict(session))) == session


def test_conquest_session_keeps_morale() -> None:
    session = make_session(mode=GameMode.CONQUEST, morale=Morale(initial=1250, allies=900, axis=0))
    restored = session_from_dict(through_json(session_to_dict(session)))
    assert restored.morale == Morale(1250, 900, 0)


def test_session_without_morale() -> None:
    assert session_from_dict(session_to_dict(make_session())).morale is None


def test_unknown_mode_becomes_unknown() -> None:
    data = session_to_dict(make_session()) | {"mode": "tug_of_war"}
    assert session_from_dict(data).mode is GameMode.UNKNOWN


def test_frame_round_trip() -> None:
    frame = Frame.build(
        31011,
        make_session(),
        [make_player("1", position=Position(1, 2, 3)), make_player("2")],
    )
    assert frame_from_dict(through_json(frame_to_dict(frame))) == frame


def test_frame_keeps_last_of_duplicate_ids() -> None:
    first = make_player("1", kills=1)
    last = make_player("1", kills=2)
    frame = Frame.build(0, make_session(), [first, make_player("2"), last])
    assert [p.id for p in frame.players] == ["1", "2"]
    assert frame.get("1") == last
    assert frame.get("missing") is None


def test_frame_is_immutable() -> None:
    frame = Frame.build(0, make_session(), [])
    with pytest.raises(AttributeError):
        frame.t = 5  # type: ignore[misc]


EVENTS: list[AnyEvent] = [
    Kill(t=128400, at=1768743533000, killer=YATO, victim=NEON, weapon="M1 GARAND"),
    Kill(t=1, killer=YATO, victim=YATO, weapon="KARABINER 98K", team_kill=True),
    Chat(t=5, at=1, player=YATO, channel=ChatChannel.UNIT, text="<b>hi</b> & bye"),
    Connect(t=6, player=NEON),
    Disconnect(t=7, player=NEON),
    TeamSwitch(t=8, name="Yato", old=Side.ALLIES, new=Side.AXIS),
    AdminCam(t=9, player=YATO, entered=True),
    Kick(t=10, name="Yato", reason="AFK"),
    Ban(t=11, name="Neon"),
    MatchStart(t=0, map_name="foy_warfare", mode=GameMode.WARFARE),
    MatchEnd(
        t=5501000, map_name="foy_warfare", mode=GameMode.WARFARE, allied_score=5, axis_score=0
    ),
    MatchEnd(t=1, map_name="x", mode=GameMode.CONQUEST, allied_score=0, axis_score=0),
]


@pytest.mark.parametrize("event", EVENTS, ids=lambda e: e.type)
def test_event_round_trip(event: AnyEvent) -> None:
    assert event_from_dict(through_json(event_to_dict(event))) == event


def test_kill_uses_recording_field_names() -> None:
    data = event_to_dict(EVENTS[0])
    assert data["type"] == "kill"
    assert data["by"]["name"] == "Yato"
    assert data["to"]["name"] == "Doctor Neon"
    assert data["at"] == 1768743533000


def test_unknown_event_type_is_skipped() -> None:
    assert event_from_dict({"type": "vote_kick", "t": 1}) is None


def test_event_without_time_is_rejected() -> None:
    data = event_to_dict(EVENTS[3])
    del data["t"]
    with pytest.raises(ValueError, match="event_from_dict"):
        event_from_dict(data)
