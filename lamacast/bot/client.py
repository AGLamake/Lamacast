"""The Discord side of the bot: the /record command and its form."""

import asyncio
import contextlib
import logging
import signal
import sys

import discord
from discord import app_commands

from lamacast.bot.delivery import deliver
from lamacast.bot.jobs import Job, JobError, Jobs

log = logging.getLogger(__name__)


class _DropDebug(logging.Filter):
    """discord.py logs whole gateway events at debug level, and a sent form holds the password."""

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= logging.INFO


logging.getLogger("discord.gateway").addFilter(_DropDebug())


class Bot(discord.Client):
    """Takes /record requests and brings the recording back to the channel they came from."""

    def __init__(self, jobs: Jobs, *, link_base: str | None = None) -> None:
        super().__init__(
            intents=discord.Intents(guilds=True),
            # Server names are written by strangers and must not ping anyone.
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
        )
        self.jobs = jobs
        self._link_base = link_base
        self._deliveries: set[asyncio.Task[None]] = set()
        self.tree = app_commands.CommandTree(self)
        self.tree.add_command(record_command)

    async def setup_hook(self) -> None:
        await self.tree.sync()

    async def on_ready(self) -> None:
        log.info("ready as %s", self.user)

    async def close(self) -> None:
        """Finish the recordings and post what there is before leaving Discord."""
        await self.jobs.close()
        if self._deliveries:
            await asyncio.wait(self._deliveries)
        await super().close()

    def deliver_later(self, job: Job, interaction: discord.Interaction) -> None:
        task = asyncio.create_task(self._deliver(job, interaction))
        self._deliveries.add(task)
        task.add_done_callback(self._deliveries.discard)

    async def _deliver(self, job: Job, interaction: discord.Interaction) -> None:
        # The interaction expires after 15 minutes, so the result is an ordinary message. If the
        # channel is gone by then, it goes to the person who asked.
        channel = interaction.channel
        targets: list[discord.abc.Messageable] = [interaction.user]
        if isinstance(channel, discord.abc.Messageable):
            targets.insert(0, channel)
        outcome = await job.done
        try:
            sent = await deliver(
                job.path,
                outcome,
                targets,
                mention=interaction.user.mention,
                size_limit=interaction.filesize_limit,
                link_base=self._link_base,
            )
        except Exception:
            log.exception("%s: delivery failed", job.path.name)
        else:
            log.info("%s: %s", job.path.name, "delivered" if sent else "nobody to deliver it to")


class RecordForm(discord.ui.Modal, title="Record a match"):
    """Asks for the server in a form: command options would stay in the command history."""

    host: discord.ui.TextInput["RecordForm"] = discord.ui.TextInput(
        label="Server address", placeholder="203.0.113.5", max_length=253
    )
    port: discord.ui.TextInput["RecordForm"] = discord.ui.TextInput(
        label="RCON port", placeholder="7779", max_length=5
    )
    password: discord.ui.TextInput["RecordForm"] = discord.ui.TextInput(
        label="RCON password", max_length=200
    )

    def __init__(self, bot: Bot) -> None:
        super().__init__(timeout=600)
        self._bot = bot

    async def on_submit(self, interaction: discord.Interaction) -> None:
        # Connecting may take longer than the three seconds Discord waits for an answer.
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            port = parse_port(self.port.value)
            job = await self._bot.jobs.start(self.host.value.strip(), port, self.password.value)
        except JobError as error:
            await interaction.edit_original_response(content=str(error))
            return
        self._bot.deliver_later(job, interaction)
        await interaction.edit_original_response(
            content="Recording. The file will be posted here when the match is over."
        )

    async def on_error(  # type: ignore[override]  # modals get no item, unlike other views
        self, interaction: discord.Interaction, error: Exception
    ) -> None:
        log.error("the form failed", exc_info=error)
        with contextlib.suppress(discord.HTTPException):
            if interaction.response.is_done():
                await interaction.edit_original_response(content="Something went wrong.")
            else:
                await interaction.response.send_message("Something went wrong.", ephemeral=True)


@app_commands.command(name="record", description="Record the running match of a server")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
async def record_command(interaction: discord.Interaction) -> None:
    if not can_post(interaction):
        await interaction.response.send_message(
            "I need permission to view this channel, send messages and attach files here.",
            ephemeral=True,
        )
        return
    assert isinstance(interaction.client, Bot)
    await interaction.response.send_modal(RecordForm(interaction.client))


def can_post(interaction: discord.Interaction) -> bool:
    allowed = interaction.app_permissions
    in_thread = isinstance(interaction.channel, discord.Thread)
    send = allowed.send_messages_in_threads if in_thread else allowed.send_messages
    return allowed.view_channel and send and allowed.attach_files


def parse_port(text: str) -> int:
    text = text.strip()
    if not (text.isascii() and text.isdigit() and 0 < int(text) < 65536):
        raise JobError("The port is a number from 1 to 65535.")
    return int(text)


async def run_bot(bot: Bot, token: str) -> None:
    """Run until interrupted; SIGTERM, which services are stopped with, counts as Ctrl+C."""
    task = asyncio.current_task()
    if sys.platform != "win32" and task:
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    async with bot:
        await bot.start(token)
