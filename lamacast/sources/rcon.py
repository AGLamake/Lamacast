"""Live source: polls the game server over RCON v2 and yields model frames."""

import asyncio
import dataclasses
import json
import time
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self

from hllrcon.exceptions import RconCommandError, RconError

from lamacast.catalog import Catalog, load_catalog
from lamacast.model import AnyEvent, Chat, Frame
from lamacast.sources.derive import derive_events
from lamacast.sources.errors import SourceAuthError, SourceError
from lamacast.sources.guard import ReadOnlyRcon
from lamacast.sources.log_poll import LogPoller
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
        log_poller: LogPoller | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self._rcon = ReadOnlyRcon(host, port, password)
        self._clock = clock
        self._catalog = catalog or load_catalog()
        self._started: float | None = None
        self._log = log_poller or LogPoller()
        self._busy = asyncio.Lock()
        self._frames: list[Frame] = []
        self._derived_from: Frame | None = None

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
        """Ask for the session and the players and combine them; `t` counts from the first read."""
        async with self._busy:
            # Session first: it says which faction is which side.
            session = await self._ask("session")
            players = await self._ask("players")
        frame = Frame.build(
            t=self._elapsed_ms(self._clock()),
            session=parse_session(session),
            players=parse_players(players, session, self._catalog),
        )
        self._frames = [*self._frames[-1:], frame]
        return frame

    async def read_events(self) -> list[AnyEvent]:
        """New admin log events since the last call, each one delivered once, oldest first."""
        async with self._busy:
            now = self._clock()
            body = {"LogBackTrackTime": self._log.window(now), "Filters": ""}
            answer = await self._execute("GetAdminLog", body, "the log")
        entries = answer.get("entries")
        logged = self._log.accept(
            entries if isinstance(entries, list) else [], now, self._elapsed_ms(now)
        )
        return sorted([*self._with_units(logged), *self._derived()], key=lambda e: e.t)

    def _derived(self) -> list[AnyEvent]:
        """What the last two frames show that the log does not say, once per frame."""
        if not self._frames or self._frames[-1] is self._derived_from:
            return []
        self._derived_from = self._frames[-1]
        previous = self._frames[-2] if len(self._frames) > 1 else None
        return derive_events(previous, self._frames[-1])

    def _with_units(self, events: list[AnyEvent]) -> list[AnyEvent]:
        """Squad chat lines say nothing of the squad; the latest frame knows it."""
        if not self._frames:
            return events
        units = {p.id: p.unit for p in self._frames[-1].players}
        return [
            dataclasses.replace(event, unit=units.get(event.player.id, ""))
            if isinstance(event, Chat) and event.channel.value == "unit"
            else event
            for event in events
        ]

    def _elapsed_ms(self, now: float) -> int:
        """Recording clock: frames and events share it, starting at the first read."""
        self._started = now if self._started is None else self._started
        return round((now - self._started) * 1000)

    async def _ask(self, section: str) -> dict[str, Any]:
        return await self._execute("GetServerInformation", {"Name": section, "Value": ""}, section)

    async def _execute(self, command: str, body: dict[str, Any], what: str) -> dict[str, Any]:
        try:
            answer = await self._rcon.execute(command, 2, body)
            data = json.loads(answer)
        except RconCommandError as error:
            raise _command_error(error) from None
        except (RconError, OSError, TimeoutError) as error:
            raise SourceError(f"lost the server during {what}: {type(error).__name__}") from None
        except json.JSONDecodeError:
            raise SourceError(f"the server sent a broken answer for {what}") from None
        if not isinstance(data, dict):
            raise SourceError(f"the server sent an unexpected answer for {what}")
        return data


def _command_error(error: RconCommandError) -> SourceError:
    if error.status_code == UNAUTHORIZED:
        return SourceAuthError("the server rejected the RCON password")
    return SourceError(f"the server refused the request (status {error.status_code})")
