import asyncio
import dataclasses
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from lamacast.model import AnyEvent, Frame
from lamacast.sources import (
    CommandNotAllowedError,
    CrconSource,
    RconSource,
    SourceAuthError,
    SourceError,
)
from lamacast.sources.crcon import CrconApi, api_base
from lamacast.sources.log_poll import LogPoller
from tests.fake_crcon import FakeCrcon
from tests.fake_rcon import FakeRconServer


class Clock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def source_for(fake: FakeCrcon, token: str | None = None, **options: Any) -> CrconSource:
    return CrconSource(fake.url, token or fake.token, **options)


def run[T](action: Callable[[CrconSource], Awaitable[T]], source: CrconSource) -> T:
    async def go() -> T:
        async with source:
            return await action(source)

    return asyncio.run(go())


def line(seconds: int, body: str) -> dict[str, str]:
    return {"timestamp": "x", "message": f"[10 ms ({seconds})] {body}"}


def endpoints(fake: FakeCrcon) -> list[str]:
    return [endpoint for _, endpoint, _ in fake.requests]


# the same match as the RCON source


def comparable(frame: Frame) -> Frame:
    """CRCON's game state leaves out the server size."""
    return dataclasses.replace(frame, session=dataclasses.replace(frame.session, max_players=0))


def test_the_stream_matches_the_rcon_source(
    fake_rcon: FakeRconServer, fake_crcon: FakeCrcon
) -> None:
    clock = Clock()
    joined = line(1768744440, "CONNECTED Player 99 (76561198000000099)")
    chat = line(
        1768744441,
        "CHAT[Team][Player 1(Allies/76561198000000001)]: push the point",
    )

    async def watch(
        source: RconSource | CrconSource, game: Any
    ) -> tuple[list[Frame], list[AnyEvent]]:
        clock.now = 100.0
        frames = [await source.read_frame()]
        await source.read_events()  # RCON hands out its window, CRCON only notes the history
        for fake in game:
            fake.admin_log["entries"] += [joined, chat]
            fake.players["players"][0]["role"] = 12
            fake.players["players"][3]["platoon"] = "BAKER"
            fake.session["matchTime"] += 4  # the match goes on while the clock moves
            fake.session["remainingMatchTime"] -= 4
        clock.now = 104.0
        frames.append(await source.read_frame())
        return frames, await source.read_events()

    async def both() -> tuple[Any, Any]:
        rcon = RconSource(fake_rcon.host, fake_rcon.port, fake_rcon.password, clock=clock)
        crcon = source_for(fake_crcon, clock=clock)
        async with rcon, crcon:
            return await watch(rcon, [fake_rcon]), await watch(crcon, [fake_crcon])

    (rcon_frames, rcon_events), (crcon_frames, crcon_events) = asyncio.run(both())
    assert [comparable(f) for f in crcon_frames] == [comparable(f) for f in rcon_frames]
    assert crcon_events == rcon_events
    kinds = {type(event).__name__ for event in crcon_events}
    assert {"Connect", "Chat", "RoleChange", "UnitSwitch"} <= kinds


def test_squads_roles_and_kills_come_back_to_the_game_s_spelling(fake_crcon: FakeCrcon) -> None:
    fake_crcon.players["players"][0].update(platoon="", role=13)  # the army commander
    fake_crcon.players["players"][1]["platoon"] = ""
    frame = run(lambda s: s.read_frame(), source_for(fake_crcon))
    commander, loner, squaddie = frame.players[0], frame.players[1], frame.players[2]
    assert commander.unit == ""
    assert commander.role == "ArmyCommander"
    assert loner.unit == ""
    assert squaddie.unit == squaddie.unit.upper() != ""
    assert commander.faction == "US"
    assert frame.players[0].loadout == "Standard Issue"


def test_a_player_crcon_could_not_read_is_off_the_map(fake_crcon: FakeCrcon) -> None:
    fake_crcon.players["players"][0]["team"] = 99
    fake_crcon.players["players"][0]["worldPosition"] = {"x": 0, "y": 0, "z": 0}
    first = run(lambda s: s.read_frame(), source_for(fake_crcon)).players[0]
    assert first.side.value == "none"
    assert first.position is None
    assert first.faction == ""


# polling


def test_the_game_state_is_read_every_five_seconds_and_its_clock_runs_between(
    fake_crcon: FakeCrcon,
) -> None:
    clock = Clock()

    async def frames(source: CrconSource) -> list[Frame]:
        read = []
        for now in (100.0, 102.0, 106.0):
            clock.now = now
            read.append(await source.read_frame())
        return read

    first, second, third = run(frames, source_for(fake_crcon, clock=clock))
    assert endpoints(fake_crcon).count("get_gamestate") == 2
    assert endpoints(fake_crcon).count("get_detailed_players") == 3
    assert second.session.remaining_time == first.session.remaining_time - 2
    assert second.session.match_time == first.session.match_time + 2
    assert third.session.remaining_time == first.session.remaining_time


def test_the_log_is_polled_at_most_every_three_seconds(fake_crcon: FakeCrcon) -> None:
    clock = Clock()

    async def polls(source: CrconSource) -> None:
        for now in (100.0, 101.0, 103.0, 104.0):
            clock.now = now
            await source.read_events()

    run(polls, source_for(fake_crcon, clock=clock))
    logs = [body for _, endpoint, body in fake_crcon.requests if endpoint == "get_recent_logs"]
    assert logs == [{"start": 0, "end": 200}, {"start": 0, "end": 200}]


def test_history_from_before_the_connection_is_not_handed_out(fake_crcon: FakeCrcon) -> None:
    clock = Clock()

    async def polls(source: CrconSource) -> list[list[AnyEvent]]:
        first = await source.read_events()
        fake_crcon.admin_log["entries"].append(
            line(1768744450, "CONNECTED Late (76561198000000099)")
        )
        clock.now = 104.0
        return [first, await source.read_events()]

    first, second = run(polls, source_for(fake_crcon, clock=clock))
    assert first == []
    assert [type(event).__name__ for event in second] == ["Connect"]


def test_after_a_failed_poll_a_longer_stretch_of_the_log_is_asked(fake_crcon: FakeCrcon) -> None:
    clock = Clock()

    async def polls(source: CrconSource) -> None:
        await source.read_events()
        fake_crcon.status = 500
        clock.now = 104.0
        with pytest.raises(SourceError):
            await source.read_events()
        fake_crcon.status = None
        await source.read_events()

    run(polls, source_for(fake_crcon, clock=clock))
    ends = [
        body["end"] for _, endpoint, body in fake_crcon.requests if endpoint == "get_recent_logs"
    ]
    assert ends == [200, 200, 5000]


def test_lines_older_than_the_memory_of_the_poller_never_come_twice() -> None:
    poller = LogPoller(quiet_start=True)
    old = {"message": "[1 ms (1000)] CONNECTED Old (76561198000000001)"}
    new = {"message": "[1 ms (2000)] CONNECTED New (76561198000000002)"}
    assert poller.accept([old], 0.0, 0) == []
    assert len(poller.accept([old, new], 1.0, 1000)) == 1
    assert poller.accept([old, new], 2.0, 2000) == []


# safety


def test_only_reading_endpoints_are_called(fake_crcon: FakeCrcon) -> None:
    async def everything(source: CrconSource) -> None:
        await source.read_frame()
        await source.read_events()

    run(everything, source_for(fake_crcon))
    assert set(endpoints(fake_crcon)) == {
        "get_version",
        "get_own_user_permissions",
        "get_gamestate",
        "get_detailed_players",
        "get_recent_logs",
    }


@pytest.mark.parametrize("endpoint", ["set_map", "do_kick", "do_message_player", "get_vip_ids"])
def test_other_endpoints_are_refused_before_any_request(
    fake_crcon: FakeCrcon, endpoint: str
) -> None:
    api = CrconApi(fake_crcon.url, fake_crcon.token)
    with pytest.raises(CommandNotAllowedError):
        asyncio.run(api.call(endpoint))
    assert fake_crcon.requests == []


def test_a_wrong_token_is_an_auth_error_without_the_token(fake_crcon: FakeCrcon) -> None:
    secret = "wrong-token-123456"
    with pytest.raises(SourceAuthError) as error:
        run(lambda s: s.read_frame(), source_for(fake_crcon, secret))
    assert secret not in f"{error.value!s} {error.value!r} {error.value.args}"


def test_the_token_stays_out_of_logs_repr_and_addresses(
    fake_crcon: FakeCrcon, caplog: pytest.LogCaptureFixture
) -> None:
    source = source_for(fake_crcon)
    fake_crcon.rights["is_superuser"] = True  # makes the source warn about the token
    with caplog.at_level(logging.DEBUG):
        run(lambda s: s.read_frame(), source)
    assert "can change the server" in caplog.text
    assert fake_crcon.token not in caplog.text
    assert fake_crcon.token not in repr(source)
    assert all(fake_crcon.token not in endpoint for endpoint in endpoints(fake_crcon))


@pytest.mark.parametrize(
    ("version", "accepted"),
    [("v12.3.0", True), ("v11.6.0", True), ("v11.5.9", False), ("v12.0.0", False), ("x", False)],
)
def test_crcon_versions_without_positions_or_with_broken_players_are_refused(
    fake_crcon: FakeCrcon, version: str, accepted: bool
) -> None:
    fake_crcon.version = version
    source = source_for(fake_crcon)
    if accepted:
        asyncio.run(source.connect())
    else:
        with pytest.raises(SourceAuthError):
            asyncio.run(source.connect())


def test_a_missing_permission_is_named(fake_crcon: FakeCrcon) -> None:
    fake_crcon.rights["permissions"] = fake_crcon.rights["permissions"][:2]
    with pytest.raises(SourceAuthError, match="can_view_recent_logs"):
        asyncio.run(source_for(fake_crcon).connect())


def test_a_forbidden_endpoint_is_an_auth_error(fake_crcon: FakeCrcon) -> None:
    async def read(source: CrconSource) -> None:
        fake_crcon.status = 403
        await source.read_frame()

    with pytest.raises(SourceAuthError, match="get_gamestate"):
        run(read, source_for(fake_crcon))


def test_a_redirect_is_not_followed(fake_crcon: FakeCrcon) -> None:
    fake_crcon.status = 302
    with pytest.raises(SourceError, match="redirects"):
        asyncio.run(source_for(fake_crcon).connect())


def test_an_unreachable_crcon_is_a_source_error() -> None:
    with pytest.raises(SourceError):
        asyncio.run(CrconSource("http://127.0.0.1:1", "token").connect())


@pytest.mark.parametrize(
    ("given", "base"),
    [
        ("crcon.example:8010", "https://crcon.example:8010/api/"),
        ("https://crcon.example/", "https://crcon.example/api/"),
        ("http://10.0.0.5:8010/api", "http://10.0.0.5:8010/api/"),
    ],
)
def test_addresses_get_https_and_the_api_path(given: str, base: str) -> None:
    assert api_base(given) == base


def test_plain_http_beyond_the_local_network_is_warned_about(
    caplog: pytest.LogCaptureFixture,
) -> None:
    CrconApi("http://10.0.0.5:8010", "t")
    assert not caplog.records
    CrconApi("http://crcon.example:8010", "t")
    assert "plain http" in caplog.text
