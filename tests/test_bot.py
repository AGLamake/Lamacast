import asyncio
import copy
import logging
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from lamacast import cli
from lamacast.bot import jobs as bot_jobs
from lamacast.bot.client import Bot, RecordForm, can_post, record_command
from lamacast.bot.delivery import deliver
from lamacast.bot.jobs import JobError, Jobs, Outcome
from lamacast.recording import RecordingReader
from tests.fake_rcon import FakeRconServer

FIXTURES = Path(__file__).parent / "fixtures" / "lcast"
MATCH = FIXTURES / "warfare.lcast"
BIG = 100_000_000


def local_jobs(folder: Path, **options: Any) -> Jobs:
    return Jobs(folder, allow_local=True, interval=0.02, **options)


def change_map(server: FakeRconServer) -> None:
    session = copy.deepcopy(server.session)
    session["mapName"] = "UTAH BEACH"
    session["mapId"] = "utahbeach_warfare"
    server.session = session


async def until(condition: Callable[[], object]) -> None:
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.01)


# jobs


def test_a_recording_ends_with_the_match(fake_rcon: FakeRconServer, tmp_path: Path) -> None:
    async def go() -> None:
        jobs = local_jobs(tmp_path / "new")
        job = await jobs.start(fake_rcon.host, fake_rcon.port, fake_rcon.password)
        await asyncio.sleep(0.2)
        assert not job.done.done()
        change_map(fake_rcon)
        async with asyncio.timeout(5):
            assert await job.done is Outcome.MATCH_OVER
        assert RecordingReader(job.path).complete
        # The server is free to be recorded again.
        await jobs.start(fake_rcon.host, fake_rcon.port, fake_rcon.password)
        await jobs.close()

    asyncio.run(go())


def test_a_match_that_never_ends_is_cut_at_the_time_limit(
    fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    async def go() -> None:
        jobs = local_jobs(tmp_path, time_limit=0.2)
        job = await jobs.start(fake_rcon.host, fake_rcon.port, fake_rcon.password)
        assert await job.done is Outcome.TIME_LIMIT
        assert RecordingReader(job.path).complete

    asyncio.run(go())


def test_closing_finishes_the_files(fake_rcon: FakeRconServer, tmp_path: Path) -> None:
    async def go() -> None:
        jobs = local_jobs(tmp_path)
        job = await jobs.start(fake_rcon.host, fake_rcon.port, fake_rcon.password)
        await asyncio.sleep(0.2)
        await jobs.close()
        assert await job.done is Outcome.STOPPED
        assert RecordingReader(job.path).complete

    asyncio.run(go())


def test_two_requests_at_once_start_one_recording(
    fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    async def go() -> None:
        jobs = local_jobs(tmp_path)
        server = (fake_rcon.host, fake_rcon.port, fake_rcon.password)
        results = await asyncio.gather(
            jobs.start(*server), jobs.start(*server), return_exceptions=True
        )
        assert sum(isinstance(result, JobError) for result in results) == 1
        await jobs.close()

    asyncio.run(go())


def test_there_is_a_limit_of_recordings(fake_rcon: FakeRconServer, tmp_path: Path) -> None:
    async def go() -> None:
        with pytest.raises(JobError, match="Too many"):
            await local_jobs(tmp_path, limit=0).start(fake_rcon.host, fake_rcon.port, "pw")

    asyncio.run(go())


def test_a_wrong_password_leaves_nothing_behind(fake_rcon: FakeRconServer, tmp_path: Path) -> None:
    async def go() -> None:
        jobs = local_jobs(tmp_path)
        with pytest.raises(JobError) as caught:
            await jobs.start(fake_rcon.host, fake_rcon.port, "wrong-secret")
        assert "password" in str(caught.value)
        assert "wrong-secret" not in str(caught.value)
        await jobs.start(fake_rcon.host, fake_rcon.port, fake_rcon.password)  # not taken
        await jobs.close()

    asyncio.run(go())


@pytest.mark.parametrize("host", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254"])
def test_the_network_of_the_bot_is_off_limits(host: str) -> None:
    with pytest.raises(JobError, match="local network"):
        asyncio.run(bot_jobs.resolve(host, 7779, allow_local=False))


def test_a_public_address_is_accepted() -> None:
    assert asyncio.run(bot_jobs.resolve("8.8.8.8", 7779, allow_local=False)) == "8.8.8.8"


# delivery


def refusal(status: int) -> discord.HTTPException:
    return discord.HTTPException(Mock(status=status, reason="no"), "no")


def send(targets: list[Any], path: Path = MATCH, **options: Any) -> bool:
    settings: dict[str, Any] = {"mention": "<@1>", "size_limit": BIG, "link_base": None} | options
    return asyncio.run(deliver(path, Outcome.MATCH_OVER, targets, **settings))


def test_a_small_recording_is_attached() -> None:
    channel = AsyncMock()
    assert send([channel])
    channel.send.assert_awaited_once()
    assert channel.send.await_args.kwargs["file"].filename == MATCH.name
    assert "<@1> The match is over." in channel.send.await_args.args[0]


def test_a_large_recording_becomes_a_link() -> None:
    channel = AsyncMock()
    assert send([channel], size_limit=10, link_base="https://example.org/files/")
    channel.send.assert_awaited_once()
    assert f"https://example.org/files/{MATCH.name}" in channel.send.await_args.args[0]


def test_a_file_discord_finds_too_large_becomes_a_link() -> None:
    channel = AsyncMock()
    channel.send.side_effect = [refusal(413), None]
    assert send([channel], link_base="https://example.org")
    assert "https://example.org/" in channel.send.await_args.args[0]


def test_without_the_channel_the_recording_goes_to_the_person() -> None:
    channel, person = AsyncMock(), AsyncMock()
    channel.send.side_effect = refusal(404)
    assert send([channel, person])
    assert "file" in person.send.await_args.kwargs


def test_an_empty_recording_is_reported(tmp_path: Path) -> None:
    channel = AsyncMock()
    assert send([channel], tmp_path / "none.lcast")
    assert "Nothing was recorded" in channel.send.await_args.args[0]


# the command


def interaction(**options: Any) -> Any:
    fake = SimpleNamespace(
        response=Mock(defer=AsyncMock(), send_message=AsyncMock(), send_modal=AsyncMock()),
        edit_original_response=AsyncMock(),
        channel=Mock(spec=discord.TextChannel, send=AsyncMock()),
        user=Mock(mention="<@1>", send=AsyncMock()),
        filesize_limit=BIG,
        app_permissions=discord.Permissions(
            view_channel=True, send_messages=True, attach_files=True
        ),
    )
    vars(fake).update(options)
    return fake


def filled_form(bot: Bot, host: str, port: str, password: str) -> RecordForm:
    form = RecordForm(bot)
    form.host._value, form.port._value, form.password._value = host, port, password
    return form


def test_record_opens_a_form_and_has_no_options(tmp_path: Path) -> None:
    async def go() -> None:
        request = interaction(client=Bot(Jobs(tmp_path)))
        await record_command.callback(request)  # type: ignore[call-arg]
        assert isinstance(request.response.send_modal.await_args.args[0], RecordForm)

    asyncio.run(go())
    assert not record_command.parameters  # options would end up in the command history
    assert record_command.guild_only
    assert record_command.default_permissions == discord.Permissions(manage_guild=True)


def test_the_bot_says_what_it_may_not_do() -> None:
    assert can_post(interaction())
    assert not can_post(interaction(app_permissions=discord.Permissions(send_messages=True)))
    thread = Mock(spec=discord.Thread)
    assert not can_post(interaction(channel=thread))


def test_the_form_records_the_match_and_posts_it(
    fake_rcon: FakeRconServer, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    async def go() -> Any:
        request = interaction()
        bot = Bot(local_jobs(tmp_path))
        form = filled_form(bot, f" {fake_rcon.host} ", str(fake_rcon.port), fake_rcon.password)
        await form.on_submit(request)
        await asyncio.sleep(0.1)
        change_map(fake_rcon)
        await until(lambda: request.channel.send.await_count)
        await bot.close()
        return request

    request = asyncio.run(go())
    request.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    posted = request.channel.send.await_args
    assert posted.kwargs["file"].filename.endswith(".lcast")
    said = [str(posted), str(request.edit_original_response.await_args), caplog.text]
    assert not any(fake_rcon.password in text for text in said)
    assert all(fake_rcon.password.encode() not in f.read_bytes() for f in tmp_path.iterdir())


def test_shutting_down_posts_the_unfinished_recording(
    fake_rcon: FakeRconServer, tmp_path: Path
) -> None:
    async def go() -> Any:
        request = interaction()
        bot = Bot(local_jobs(tmp_path))
        await filled_form(bot, fake_rcon.host, str(fake_rcon.port), fake_rcon.password).on_submit(
            request
        )
        await asyncio.sleep(0.2)
        await bot.close()
        return request

    assert "shut down" in asyncio.run(go()).channel.send.await_args.args[0]


@pytest.mark.parametrize("port", ["", "0", "65536", "port", "²"])
def test_a_bad_port_is_explained(tmp_path: Path, port: str) -> None:
    async def go() -> Any:
        request = interaction()
        await filled_form(Bot(Jobs(tmp_path)), "203.0.113.5", port, "pw").on_submit(request)
        return request

    answer = asyncio.run(go()).edit_original_response.await_args.kwargs["content"]
    assert "65535" in answer


def test_gateway_events_are_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    logging.getLogger("discord.gateway").setLevel(logging.DEBUG)
    try:
        logging.getLogger("discord.gateway").debug("WebSocket Event: %s", {"value": "secret-pw"})
    finally:
        logging.getLogger("discord.gateway").setLevel(logging.NOTSET)
    assert "secret-pw" not in caplog.text


def test_a_rejected_bot_token_is_reported_not_raised(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(cli.DISCORD_TOKEN_VARIABLE, "bad-token")
    monkeypatch.setattr(Bot, "start", AsyncMock(side_effect=discord.LoginFailure("no")))
    assert cli.main(["bot"]) == 1
    err = capsys.readouterr().err
    assert "token" in err
    assert "bad-token" not in err
