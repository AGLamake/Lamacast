"""Live source: polls the game server over RCON v2 and yields model frames."""

import asyncio
import json
import time
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self

from hllrcon.exceptions import RconCommandError, RconError

from lamacast.catalog import Catalog, load_catalog
from lamacast.model import Frame
from lamacast.sources.errors import SourceAuthError, SourceError
from lamacast.sources.guard import ReadOnlyRcon
from lamacast.sources.rcon_parse import parse_players, parse_session

UNAUTHORIZED = 401


class RconSource:
    """Reads players and session with reading commands only; the password stays inside."""

    def __init__(
        self,
        host: str,
        port: int,
        password: str,
        *,
        clock: Callable[[], float] = time.monotonic,
        catalog: Catalog | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self._rcon = ReadOnlyRcon(host, port, password)
        self._clock = clock
        self._catalog = catalog or load_catalog()
        self._started: float | None = None
        self._busy = asyncio.Lock()

    def __repr__(self) -> str:
        return f"RconSource({self.host!r}, {self.port})"

    async def __aenter__(self) -> Self:
        await self.connect()
        return self

    async def __aexit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    async def connect(self) -> None:
        try:
            await self._rcon.connect()
        except RconCommandError as error:
            raise _command_error(error) from None
        except (RconError, OSError, TimeoutError) as error:
            raise SourceError(f"cannot connect to the server: {type(error).__name__}") from None

    def close(self) -> None:
        self._rcon.disconnect()

    async def read_frame(self) -> Frame:
        """Ask for the session and the players and combine them; `t` counts from the first frame."""
        async with self._busy:
            # Session first: it says which faction is which side.
            session = await self._ask("session")
            players = await self._ask("players")
        now = self._clock()
        self._started = now if self._started is None else self._started
        return Frame.build(
            t=round((now - self._started) * 1000),
            session=parse_session(session),
            players=parse_players(players, session, self._catalog),
        )

    async def _ask(self, section: str) -> dict[str, Any]:
        body = {"Name": section, "Value": ""}
        try:
            answer = await self._rcon.execute("GetServerInformation", 2, body)
            data = json.loads(answer)
        except RconCommandError as error:
            raise _command_error(error) from None
        except (RconError, OSError, TimeoutError) as error:
            raise SourceError(f"lost the server during {section}: {type(error).__name__}") from None
        except json.JSONDecodeError:
            raise SourceError(f"the server sent a broken {section} answer") from None
        if not isinstance(data, dict):
            raise SourceError(f"the server sent an unexpected {section} answer")
        return data


def _command_error(error: RconCommandError) -> SourceError:
    if error.status_code == UNAUTHORIZED:
        return SourceAuthError("the server rejected the RCON password")
    return SourceError(f"the server refused the request (status {error.status_code})")
