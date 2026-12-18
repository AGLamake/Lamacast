import asyncio
import copy
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from lamacast.model import GameMode, Side
from lamacast.sources import CommandNotAllowedError, RconSource, SourceAuthError, SourceError
from lamacast.sources.guard import ReadOnlyRcon, check_allowed
from tests.fake_rcon import FakeRconServer

SECRET = "s3cret-pw-xyz"


def source_for(server: FakeRconServer, password: str | None = None, **options: Any) -> RconSource:
    return RconSource(server.host, server.port, password or server.password, **options)


def run[T](action: Callable[[RconSource], Awaitable[T]], source: RconSource) -> T:
    async def go() -> T:
        async with source:
            return await action(source)

    return asyncio.run(go())


def test_frame_has_players_and_session(fake_rcon: FakeRconServer) -> None:
    frame = run(lambda s: s.read_frame(), source_for(fake_rcon))
    assert len(frame.players) == 12
    assert frame.session.map_name == "foy_warfare"
    assert frame.session.mode is GameMode.WARFARE
    assert frame.session.allied_score == 3
    assert frame.session.morale is None


def test_players_get_sides_roles_and_scores(fake_rcon: FakeRconServer) -> None:
    frame = run(lambda s: s.read_frame(), source_for(fake_rcon))
    first = frame.players[0]
    assert first.side is Side.ALLIES
    assert first.faction == "US"
    assert first.role == "HeavyMachineGunner"
    assert first.kills == 2
    assert first.score.defense == 120
    assert first.position is not None
    assert {p.side for p in frame.players} == {Side.ALLIES, Side.AXIS}


def test_frame_time_counts_from_the_first_frame(fake_rcon: FakeRconServer) -> None:
    ticks = iter([100.0, 101.5])

    async def two(source: RconSource) -> tuple[int, int]:
        return (await source.read_frame()).t, (await source.read_frame()).t

    source = source_for(fake_rcon, clock=lambda: next(ticks))
    assert run(two, source) == (0, 1500)


def test_only_reading_commands_are_sent(fake_rcon: FakeRconServer) -> None:
    run(lambda s: s.read_frame(), source_for(fake_rcon))
    assert fake_rcon.commands == [
        ("GetServerInformation", {"Name": "session", "Value": ""}),
        ("GetServerInformation", {"Name": "players", "Value": ""}),
    ]


@pytest.mark.parametrize(
    ("command", "body"),
    [
        ("GetServerInformation", {"Name": "players", "Value": ""}),
        ("GetServerInformation", {"Name": "session", "Value": ""}),
        ("GetAdminLog", {"LogBackTrackTime": 60, "Filters": ""}),
        ("GetClientReferenceData", "SetSectorLayout"),
    ],
)
def test_reading_commands_pass_the_whitelist(command: str, body: str | dict[str, Any]) -> None:
    check_allowed(command, body)


@pytest.mark.parametrize(
    ("command", "body"),
    [
        ("KickPlayer", {"PlayerId": "1", "Reason": "x"}),
        ("ChangeMap", "foy_warfare"),
        ("GetServerInformation", {"Name": "vipplayers", "Value": ""}),
        ("GetServerInformation", "players"),
        ("GetClientReferenceData", "RemoveVip"),
        ("GetClientReferenceData", {"Name": "SetSectorLayout"}),
        ("getadminlog", ""),
        ("", ""),
    ],
)
def test_other_commands_are_refused(command: str, body: str | dict[str, Any]) -> None:
    with pytest.raises(CommandNotAllowedError):
        check_allowed(command, body)


def test_changing_commands_never_reach_the_server(fake_rcon: FakeRconServer) -> None:
    rcon = ReadOnlyRcon(fake_rcon.host, fake_rcon.port, fake_rcon.password)

    async def try_everything() -> None:
        for attempt in (
            rcon.kick_player("1", "bye"),
            rcon.broadcast("hello"),
            rcon.change_map("foy_warfare"),
            rcon.remove_vip("1"),
            rcon.execute("PermanentBan", 2, {"PlayerId": "1"}),
        ):
            with pytest.raises(CommandNotAllowedError):
                await attempt
        rcon.disconnect()

    asyncio.run(try_everything())
    assert fake_rcon.commands == []


def test_wrong_password_is_an_auth_error_without_the_password(fake_rcon: FakeRconServer) -> None:
    with pytest.raises(SourceAuthError) as error:
        run(lambda s: s.read_frame(), source_for(fake_rcon, SECRET))
    assert SECRET not in f"{error.value!s} {error.value!r} {error.value.args}"


def test_password_stays_out_of_logs_and_repr(
    fake_rcon: FakeRconServer, caplog: pytest.LogCaptureFixture
) -> None:
    fake_rcon.password = SECRET
    source = source_for(fake_rcon)
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("lamacast.sources.rcon.transport").setLevel(logging.DEBUG)
        run(lambda s: s.read_frame(), source)
    assert SECRET not in caplog.text
    assert SECRET not in repr(source)
    assert SECRET not in str(source.__dict__.get("host", ""))


def test_unreachable_server_is_a_source_error() -> None:
    source = RconSource("127.0.0.1", 1, SECRET)
    with pytest.raises(SourceError) as error:
        asyncio.run(source.connect())
    assert SECRET not in str(error.value)


def test_reads_again_after_the_server_drops_the_connection(fake_rcon: FakeRconServer) -> None:
    async def two_reads(source: RconSource) -> int:
        await source.read_frame()
        fake_rcon.drop_clients()
        await asyncio.sleep(0.2)
        return len((await source.read_frame()).players)

    assert run(two_reads, source_for(fake_rcon)) == 12


def test_one_bad_player_does_not_spoil_the_list(fake_rcon: FakeRconServer) -> None:
    players = copy.deepcopy(fake_rcon.players)
    players["players"][0]["platform"] = "a-new-platform"
    players["players"][1]["role"] = 99
    players["players"][2]["team"] = 7
    players["players"][3] = {"name": "no id"}
    players["players"][4] = "garbage"
    fake_rcon.players = players
    frame = run(lambda s: s.read_frame(), source_for(fake_rcon))
    assert len(frame.players) == 10
    assert frame.players[0].id == "76561198000000001"
    assert frame.players[1].role == "99"
    unsided = next(p for p in frame.players if p.id == players["players"][2]["iD"])
    assert unsided.side is Side.NONE
    assert unsided.faction == ""


def test_player_at_the_origin_is_off_the_map(fake_rcon: FakeRconServer) -> None:
    fake_rcon.players["players"][0]["worldPosition"] = {"x": 0, "y": 0, "z": 0}
    frame = run(lambda s: s.read_frame(), source_for(fake_rcon))
    assert frame.players[0].position is None


def test_conquest_session_carries_morale(fake_rcon: FakeRconServer) -> None:
    fake_rcon.session.update(
        {"gameMode": "Conquest", "alliedMorale": 900, "axisMorale": 750, "initialMorale": 1000}
    )
    session = run(lambda s: s.read_frame(), source_for(fake_rcon)).session
    assert session.mode is GameMode.CONQUEST
    assert session.morale is not None
    assert (session.morale.initial, session.morale.allies, session.morale.axis) == (1000, 900, 750)


@pytest.mark.parametrize(
    ("raw", "mode"),
    [
        ("Warfare", GameMode.WARFARE),
        ("Skirmish", GameMode.SKIRMISH),
        ("USOffensive", GameMode.OFFENSIVE),
        ("GEROffensive", GameMode.OFFENSIVE),
        ("Something New", GameMode.UNKNOWN),
    ],
)
def test_game_mode_names(fake_rcon: FakeRconServer, raw: str, mode: GameMode) -> None:
    fake_rcon.session["gameMode"] = raw
    assert run(lambda s: s.read_frame(), source_for(fake_rcon)).session.mode is mode


def test_events_are_read_once_across_polls(fake_rcon: FakeRconServer) -> None:
    async def poll_three_times(source: RconSource) -> list[int]:
        first = await source.read_events()
        again = await source.read_events()
        fake_rcon.admin_log["entries"].append(
            {
                "timestamp": "2026-01-18T13:53:10",
                "message": "[100 ms (1768744440)] CONNECTED Player 99 (76561198000000099)",
            }
        )
        new = await source.read_events()
        return [len(first), len(again), len(new)]

    assert run(poll_three_times, source_for(fake_rcon)) == [4, 0, 1]


def test_log_window_grows_with_the_time_since_the_last_poll(fake_rcon: FakeRconServer) -> None:
    ticks = iter([0.0, 30.0])

    async def two_polls(source: RconSource) -> None:
        await source.read_events()
        await source.read_events()

    run(two_polls, source_for(fake_rcon, clock=lambda: next(ticks)))
    spans = [body["LogBackTrackTime"] for name, body in fake_rcon.commands if name == "GetAdminLog"]
    assert spans == [10, 40]


def test_unrecognised_log_lines_do_not_break_the_source(fake_rcon: FakeRconServer) -> None:
    fake_rcon.admin_log["entries"].insert(
        0,
        {"timestamp": "x", "message": "[1 ms (1768744429)] VOTESYS: Vote [3] completed. Result: X"},
    )
    events = run(lambda s: s.read_events(), source_for(fake_rcon))
    assert len(events) == 4
