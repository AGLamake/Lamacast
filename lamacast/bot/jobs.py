"""The recordings the bot has running, apart from anything Discord."""

import asyncio
import ipaddress
import logging
import secrets
import socket
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto
from pathlib import Path

from lamacast.service.match import record_match
from lamacast.sources import RconSource, SourceError

log = logging.getLogger(__name__)
TIME_LIMIT = 4 * 3600.0  # longer than any match; an idle server may never report an end


class JobError(Exception):
    """A recording that cannot start; the message is shown to the person who asked."""


class Outcome(Enum):
    MATCH_OVER = auto()
    TIME_LIMIT = auto()
    SERVER_LOST = auto()
    STOPPED = auto()
    FAILED = auto()


@dataclass(frozen=True, slots=True)
class Job:
    path: Path
    done: asyncio.Task[Outcome]


class Jobs:
    """Starts recordings and stops them all when the bot goes down.

    A password lives only in the source of its recording and goes away with it.
    """

    def __init__(
        self,
        folder: Path,
        *,
        limit: int = 5,
        allow_local: bool = False,
        interval: float = 1.0,
        time_limit: float = TIME_LIMIT,
    ) -> None:
        self._folder = folder
        self._limit = limit
        self._allow_local = allow_local
        self._interval = interval
        self._time_limit = time_limit
        self._servers: set[tuple[str, int]] = set()
        self._running: set[asyncio.Task[Outcome]] = set()

    async def start(self, host: str, port: int, password: str) -> Job:
        """Connect and start recording; raises JobError if either is not possible."""
        server = (await resolve(host, port, allow_local=self._allow_local), port)
        if server in self._servers:
            raise JobError("This server is already being recorded.")
        if len(self._servers) >= self._limit:
            raise JobError("Too many matches are being recorded right now, try again later.")
        self._servers.add(server)  # before connecting, so a second request sees it
        source = RconSource(*server, password)
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            await source.connect()
        except BaseException as error:
            source.close()
            self._servers.discard(server)
            if isinstance(error, SourceError):
                raise JobError(f"Could not start: {error}.") from None
            raise
        # The random part keeps links to published recordings from being guessed.
        name = f"match_{datetime.now():%Y%m%d_%H%M%S}_{secrets.token_hex(8)}.lcast"
        path = self._folder / name
        task = asyncio.create_task(self._record(source, path, server))
        self._running.add(task)
        task.add_done_callback(self._running.discard)
        log.info("recording to %s", path)
        return Job(path, task)

    async def close(self) -> None:
        """Stop every recording and wait until the files are finished."""
        running = list(self._running)
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)

    async def _record(self, source: RconSource, path: Path, server: tuple[str, int]) -> Outcome:
        try:
            async with asyncio.timeout(self._time_limit):
                await record_match(source, path, self._interval)
        except TimeoutError:
            return Outcome.TIME_LIMIT
        except SourceError as error:
            log.warning("%s: %s", path.name, error)
            return Outcome.SERVER_LOST
        except asyncio.CancelledError:
            return Outcome.STOPPED
        except Exception:
            log.exception("%s: recording failed", path.name)
            return Outcome.FAILED
        finally:
            source.close()
            self._servers.discard(server)
        return Outcome.MATCH_OVER


async def resolve(host: str, port: int, *, allow_local: bool) -> str:
    """The IPv4 address of a game server.

    Requests come from strangers, so addresses inside the bot's own network are refused. The
    caller connects to the address checked here, not to the name, which could change its answer.
    """
    try:
        found = await asyncio.get_running_loop().getaddrinfo(
            host, port, family=socket.AF_INET, type=socket.SOCK_STREAM
        )
    except (OSError, UnicodeError):
        raise JobError("There is no server at this address.") from None
    address = str(found[0][4][0])
    ip = ipaddress.ip_address(address)
    if not allow_local and (not ip.is_global or ip.is_multicast):
        raise JobError("Servers in a local network cannot be recorded.")
    return address
