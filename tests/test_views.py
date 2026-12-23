import asyncio
import dataclasses
import json
from typing import Any

import pytest
from websockets.asyncio.client import connect

from lamacast import cli
from lamacast.analysis import Spawn, SpawnKind, Stats, Vehicle, VehicleKind
from lamacast.model import (
    AdminCam,
    AnyEvent,
    Ban,
    Chat,
    ChatChannel,
    Frame,
    GameMode,
    Kick,
    Kill,
    LevelUp,
    LogLine,
    Player,
    PlayerRef,
    PlayerScore,
    Position,
    RoleChange,
    Score,
    Session,
    Side,
    UnitCreated,
    UnitSwitch,
)
from lamacast.service import (
    LivePacing,
    ObservationSession,
    PublicView,
    StreamHub,
    StreamServer,
    TeamView,
    Update,
    View,
    protocol,
)
from lamacast.service.views import OPEN_EVENTS, TEAM_EVENTS, AdminView
from tests.test_stream import QueueSource, Stream, decode, until

ALLY = "76561190000000001"
ENEMY = "76561190000000002"
ALLY_REF = PlayerRef(ALLY, "Ally", Side.ALLIES)
ENEMY_REF = PlayerRef(ENEMY, "Enemy", Side.AXIS)
SCORE = Score(combat=77)


def player(id: str, name: str, side: Side, x: int) -> Player:
    return Player(
        id,
        name,
        side,
        unit=f"{name}Squad",
        role=f"{name}Role",
        loadout=f"{name}Loadout",
        level=40,
        kills=3,
        score=SCORE,
        position=Position(x, x, x),
    )


def spawn(side: Side, x: int) -> Spawn:
    return Spawn(x, x, side, SpawnKind.GARRISON, 0, 1, "", frozenset())


def update(*events: AnyEvent, ally_side: Side = Side.ALLIES) -> Update:
    session = Session("Server", "foy_warfare", GameMode.WARFARE)
    players = (player(ALLY, "Ally", ally_side, 11111), player(ENEMY, "Enemy", Side.AXIS, 22222))
    return Update(
        frame=Frame(1000, session, players),
        events=events,
        spawns=(spawn(Side.ALLIES, 33333), spawn(Side.AXIS, 44444)),
        vehicles=(
            Vehicle(Side.ALLIES, "AllySquad", 55555, 0, VehicleKind.ARMOR, (ALLY,)),
            Vehicle(Side.AXIS, "EnemySquad", 66666, 0, VehicleKind.ARMOR, (ENEMY,)),
        ),
        active_points=(None,) * 5,
        allies=Stats(1, 3, 0, 0, SCORE),
        axis=Stats(1, 3, 0, 0, SCORE),
    )


EVENTS: tuple[AnyEvent, ...] = (
    Kill(t=1, killer=ALLY_REF, victim=ENEMY_REF, weapon="M1"),
    Chat(t=2, player=ENEMY_REF, channel=ChatChannel.TEAM, text="secret words"),
    AdminCam(t=3, player=ALLY_REF, entered=True),
    Kick(t=4, name="Someone"),
    Ban(t=5, name="Someone"),
    LogLine(t=6, text="raw line"),
    RoleChange(t=7, player=ALLY_REF, old="AllyRole", new="AllyRole"),
    RoleChange(t=8, player=ENEMY_REF, old="EnemyRole", new="EnemyRole"),
    UnitSwitch(t=9, player=ENEMY_REF, old="", new="EnemySquad"),
    UnitCreated(t=10, side=Side.AXIS, unit="EnemySquad"),
    LevelUp(t=11, player=ENEMY_REF, old=39, new=40),
    PlayerScore(t=12, player=ENEMY_REF, score=SCORE, kills=3, deaths=0),
)


def sent(view: View, given: Update) -> str:
    return protocol.update_message(view.show(given))


def event_kinds(text: str) -> list[str]:
    return [event["type"] for event in json.loads(text)["events"]]


# the team of one player


def test_the_team_view_sends_nothing_of_the_other_team_that_the_player_cannot_see() -> None:
    text = sent(TeamView(ALLY), update(*EVENTS))
    for secret in ("22222", "44444", "66666", "EnemySquad", "EnemyRole", "EnemyLoadout"):
        assert secret not in text
    for own in ("11111", "33333", "55555", "AllySquad", "AllyRole"):
        assert own in text
    assert event_kinds(text) == ["kill", "role_change"]
    assert json.loads(text)["axis"]["score"]["combat"] == 0


@pytest.mark.parametrize("given", [update(ally_side=Side.NONE), update()])
def test_without_a_team_nobody_is_on_the_map(given: Update) -> None:
    streamer = ALLY if given.frame.players[0].side is Side.NONE else "someone who left"
    message = json.loads(sent(TeamView(streamer), given))
    assert [p["pos"] for p in message["frame"]["players"]] == [None, None]
    assert message["spawns"] == message["vehicles"] == []


def test_the_team_view_follows_the_player_to_the_other_side() -> None:
    view = TeamView(ALLY)
    assert "44444" not in sent(view, update())
    text = sent(view, update(ally_side=Side.AXIS))
    assert "44444" in text
    assert "33333" not in text


# public


def test_the_public_view_hides_spawns_chat_admins_and_ids() -> None:
    text = sent(PublicView(), update(*EVENTS))
    for secret in (ALLY, ENEMY, "33333", "44444", "secret words", "raw line", "Someone"):
        assert secret not in text
    assert "11111" in text
    assert "22222" in text
    assert not {"chat", "admin_cam", "kick", "ban", "log"} & set(event_kinds(text))


@pytest.mark.parametrize("make", [PublicView, lambda: TeamView(ALLY)])
def test_a_number_stands_for_the_same_player_everywhere(make: Any) -> None:
    view = make()
    first, second = (json.loads(sent(view, update(*EVENTS))) for _ in range(2))
    ally, enemy = (p["id"] for p in first["frame"]["players"])
    assert first == second
    assert first["events"][0]["by"]["id"] == ally
    assert first["events"][0]["to"]["id"] == enemy
    assert first["vehicles"][0]["crew"] == [ally]
    assert ALLY not in json.dumps(first)
    assert ENEMY not in json.dumps(first)


@pytest.mark.parametrize("delay", [0, 179, 3601, float("nan")])
def test_a_public_view_must_be_minutes_late(delay: float) -> None:
    with pytest.raises(ValueError, match="3 to 60 minutes"):
        PublicView(delay)


def test_events_that_others_see_have_no_fields_nobody_thought_about() -> None:
    """Events pass whole: decide here whether a new field of theirs may be shown."""
    known = {"t", "at", "killer", "victim", "weapon", "team_kill", "player", "name", "old", "new"}
    known |= {"map_name", "mode", "allied_score", "axis_score", "side", "unit"}
    known |= {"score", "kills", "deaths"}
    shown = {f.name for kind in OPEN_EVENTS + TEAM_EVENTS for f in dataclasses.fields(kind)}
    assert shown <= known
    assert {f.name for f in dataclasses.fields(PlayerRef)} == {"id", "name", "side"}


# the delay


class Late:
    """Everything, a moment later."""

    name = "admin"

    def __init__(self, delay: float) -> None:
        self.delay = delay

    def show(self, update: Update) -> Update:
        return update


def late_stream(delay: float) -> Stream:
    stream = Stream()
    stream.hub = StreamHub(stream.session, view=Late(delay))
    return stream


def test_updates_and_snapshots_wait_for_the_delay() -> None:
    async def go() -> None:
        stream = late_stream(0.3)
        clock = asyncio.get_running_loop().time
        _, client = stream.hub.join()
        stream.start()
        began = clock()
        stream.source.put(1)
        await asyncio.sleep(0.1)
        stream.source.put(2)
        assert stream.hub.join()[0] is None
        assert decode(await anext(client))["frame"]["t"] == 1000
        assert clock() - began >= 0.29
        assert decode(stream.hub.join()[0])["frame"]["t"] == 1000
        assert decode(await anext(client))["frame"]["t"] == 2000
        assert clock() - began >= 0.39
        await stream.finish()

    asyncio.run(go())


def test_the_end_of_the_match_is_late_too() -> None:
    async def go() -> None:
        stream = late_stream(0.3)
        _, client = stream.hub.join()
        stream.start()
        stream.source.put(1)
        stream.source.end()
        await until(lambda: stream.session.reason is not None)
        assert not stream.hub.ended
        assert [decode(m)["frame"]["t"] async for m in client] == [1000]
        await stream.finish()

    asyncio.run(go())


def test_a_stopped_stream_ends_at_once_and_drops_what_it_held() -> None:
    async def go() -> None:
        stream = late_stream(60)
        everything = stream.session.subscribe()
        _, client = stream.hub.join()
        stream.start()
        stream.source.put(1)
        await anext(everything)
        stream.session.stop()
        stream.source.put(2)  # the read in progress
        async with asyncio.timeout(5):
            assert [m async for m in client] == []
        assert stream.hub.ended
        assert stream.hub.join()[0] is None

    asyncio.run(go())


def test_a_cancelled_hub_lets_its_clients_go() -> None:
    async def go() -> None:
        stream = late_stream(60)
        _, client = stream.hub.join()
        relay = asyncio.create_task(stream.hub.run())
        await asyncio.sleep(0)
        relay.cancel()
        async with asyncio.timeout(5):
            assert [m async for m in client] == []

    asyncio.run(go())


# over the wire


def test_a_client_without_delay_never_gets_positions_of_the_other_team() -> None:
    async def go() -> list[str]:
        source = QueueSource()
        session = ObservationSession(source, pacing=LivePacing(0))
        hub = StreamHub(session, view=TeamView(ALLY))
        tasks = [asyncio.create_task(session.run()), asyncio.create_task(hub.run())]
        async with (
            StreamServer(hub, "live", port=0) as server,
            connect(server.url) as early,
        ):
            await early.recv()  # hello
            source.items.put_nowait((update().frame, list(EVENTS)))
            texts = [str(await early.recv())]
            async with connect(server.url) as late:
                texts += [str(await late.recv()), str(await late.recv())]
            source.end()
            await asyncio.gather(*tasks)
        return texts

    seen, hello, snapshot = asyncio.run(go())
    assert json.loads(hello)["type"] == "hello"
    assert json.loads(snapshot)["type"] == "snapshot"
    for text in (seen, snapshot):
        assert "11111" in text
        assert "22222" not in text
        assert ENEMY not in text


def test_serve_takes_the_view_from_the_command_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    views: list[Any] = []

    def fake_serve(args: Any, view: Any) -> int:
        views.append(view)
        return 0

    monkeypatch.setattr(cli, "run_serve", fake_serve)
    for extra in ([], ["--public"], ["--public", "10"], ["--team-of", ALLY]):
        cli.main(["serve", "--replay", "m.lcast", *extra])
    assert views[0] is None
    assert [views[1].delay, views[2].delay] == [300, 600]
    assert isinstance(views[3], TeamView)
    with pytest.raises(SystemExit):
        cli.main(["serve", "--replay", "m.lcast", "--public", "1"])
    assert "3 to 60 minutes" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("view", "name"), [(AdminView(), "admin"), (PublicView(), "public"), (TeamView("1"), "team")]
)
def test_a_hub_tells_what_its_view_shows(view: View, name: str) -> None:
    assert StreamHub(Stream().session, view=view).view_name == name
