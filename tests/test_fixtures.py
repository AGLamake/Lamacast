import asyncio
import json
from pathlib import Path

import pytest
from hllrcon import HLLRcon
from hllrcon.exceptions import RconCommandError

from tests.fake_rcon import FakeRconServer


def read_lines(path: Path) -> list[str]:
    return path.read_text("utf-8").splitlines()


def test_sample_recording_has_frames_kills_and_chat(recordings: Path) -> None:
    frames = [json.loads(line) for line in read_lines(recordings / "sample_warfare.jsonl")]
    assert len(frames) == 5
    assert all(frame["players"] and frame["kills"] and frame["chat"] for frame in frames)
    assert frames[0]["session"]["map_name"] == "foy_warfare"


def test_sample_recording_is_small(recordings: Path) -> None:
    assert (recordings / "sample_warfare.jsonl").stat().st_size < 100_000


def test_sample_recording_has_no_real_names(recordings: Path) -> None:
    text = (recordings / "sample_warfare.jsonl").read_text("utf-8")
    assert "Test server" in text
    assert "Player 1" in text
    assert "7656119800000" in text


def test_empty_recording_is_empty(recordings: Path) -> None:
    assert (recordings / "empty.jsonl").stat().st_size == 0


def test_truncated_recording_breaks_on_the_last_line(recordings: Path) -> None:
    lines = read_lines(recordings / "truncated.jsonl")
    for line in lines[:-1]:
        json.loads(line)
    with pytest.raises(json.JSONDecodeError):
        json.loads(lines[-1])


def test_fake_server_answers_a_real_client(fake_rcon: FakeRconServer) -> None:
    async def ask() -> tuple[int, str, int]:
        rcon = HLLRcon(fake_rcon.host, fake_rcon.port, fake_rcon.password)
        async with rcon.connection():
            players = await rcon.get_players()
            session = await rcon.get_server_session()
            log = await rcon.get_admin_log(60)
        return len(players.players), session.map_id, len(log.entries)

    assert asyncio.run(ask()) == (12, "foy_warfare", 4)


def test_fake_server_rejects_a_wrong_password(fake_rcon: FakeRconServer) -> None:
    async def connect() -> None:
        await HLLRcon(fake_rcon.host, fake_rcon.port, "wrong").connect()

    with pytest.raises(RconCommandError) as error:
        asyncio.run(connect())
    assert error.value.status_code == 401


def test_fake_server_records_the_commands_it_got(fake_rcon: FakeRconServer) -> None:
    async def ask() -> None:
        rcon = HLLRcon(fake_rcon.host, fake_rcon.port, fake_rcon.password)
        async with rcon.connection():
            await rcon.get_players()
            await rcon.get_admin_log(30)

    asyncio.run(ask())
    assert [name for name, _ in fake_rcon.commands] == ["GetServerInformation", "GetAdminLog"]


def test_fake_server_can_drop_clients(fake_rcon: FakeRconServer) -> None:
    async def ask() -> bool:
        rcon = HLLRcon(fake_rcon.host, fake_rcon.port, fake_rcon.password)
        await rcon.connect()
        fake_rcon.drop_clients()
        await asyncio.sleep(0.2)
        return rcon.is_connected()

    assert not asyncio.run(ask())
