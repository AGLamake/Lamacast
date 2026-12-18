"""Read-only guard: the only RCON commands Lamacast may send, and a quiet transport log."""

import logging
from typing import Any

from hllrcon import HLLRcon

from lamacast.sources.errors import CommandNotAllowedError

# Command -> allowed arguments (None: any). The argument matters: GetClientReferenceData
# with "RemoveVip" would return the VIP list, so it is not enough to check the "Get" prefix.
ALLOWED: dict[str, frozenset[str] | None] = {
    "GetServerInformation": frozenset({"players", "session", "serverconfig", "mapsequence"}),
    "GetAdminLog": None,
    "GetClientReferenceData": frozenset({"SetSectorLayout", "AddMapToRotation"}),
}

transport_log = logging.getLogger("lamacast.sources.rcon.transport")


class _DropDebug(logging.Filter):
    """hllrcon logs whole requests at debug level, and the login request holds the password."""

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= logging.INFO


transport_log.addFilter(_DropDebug())


def check_allowed(command: str, body: str | dict[str, Any]) -> None:
    """Raise CommandNotAllowedError unless this command with this argument only reads."""
    if command not in ALLOWED:
        raise CommandNotAllowedError(f"command {command!r} is not on the read-only list")
    allowed = ALLOWED[command]
    if allowed is None:
        return
    # GetServerInformation names its section in the body, GetClientReferenceData is a bare string.
    if command == "GetServerInformation":
        argument = body.get("Name") if isinstance(body, dict) else None
    else:
        argument = body
    if not isinstance(argument, str) or argument not in allowed:
        raise CommandNotAllowedError(f"{command} with {argument!r} is not on the read-only list")


class ReadOnlyRcon(HLLRcon):
    """An hllrcon client whose every command goes through the whitelist.

    All hllrcon methods end in `execute`, so the mutating ones (kick, ban, change_map...)
    are refused here before anything reaches the socket.
    """

    def __init__(self, host: str, port: int, password: str) -> None:
        super().__init__(host, port, password, logger=transport_log)

    async def execute(
        self,
        command: str,
        version: int,
        body: str | dict[str, Any] = "",
    ) -> str:
        check_allowed(command, body)
        return await super().execute(command, version, body)
