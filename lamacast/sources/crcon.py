"""Live source through the CRCON API: the frames and events of RCON, with a view-only token.

The admin keeps the RCON password; Lamacast gets a token that can only look (docs/research R3).
"""

import asyncio
import dataclasses
import ipaddress
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlsplit

from lamacast.catalog import Catalog, load_catalog
from lamacast.model import AnyEvent, Frame, Session
from lamacast.sources.crcon_parse import (
    PERMISSIONS,
    can_do_more,
    missing_permissions,
    parse_gamestate,
    parse_players,
    parse_version,
)
from lamacast.sources.derive import FrameWatch
from lamacast.sources.errors import CommandNotAllowedError, SourceAuthError, SourceError
from lamacast.sources.log_poll import LogPoller

log = logging.getLogger(__name__)

READING = frozenset({"get_version", "get_own_user_permissions", *PERMISSIONS.values()})
OLDEST = (11, 6, 0)  # player positions appeared in this version
BROKEN = {(12, 0, 0)}  # sends broken player data, fixed in 12.0.1
GAMESTATE_PERIOD = 5.0  # seconds; CRCON caches it for two anyway
LOG_PERIOD = 3.0  # CRCON itself fetches the log about every two seconds
LOG_LINES = 200
CATCH_UP_LINES = 5000  # after a failed poll, to bridge the gap
TIMEOUT = 10.0


def api_base(url: str) -> str:
    """The API root of a CRCON address; https unless the address says otherwise."""
    if "://" not in url:
        url = "https://" + url
    url = url.rstrip("/")
    return (url if url.endswith("/api") else url + "/api") + "/"


def is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_private or address.is_loopback


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the token to whatever address it names; refuse to follow."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class CrconApi:
    """Calls the reading endpoints of the CRCON API; the token travels only in a header."""

    def __init__(self, url: str, token: str, timeout: float = TIMEOUT) -> None:
        self.base = api_base(url)
        self._token = token
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect())
        parts = urlsplit(self.base)
        if parts.scheme == "http" and not is_local(parts.hostname or ""):
            log.warning("CRCON over plain http: the token can be read on the way")

    def __repr__(self) -> str:
        return f"CrconApi({self.base!r})"

    async def call(self, endpoint: str, body: dict[str, Any] | None = None) -> Any:
        """The `result` of an endpoint; a body makes it a POST, as get_recent_logs needs."""
        if endpoint not in READING:
            raise CommandNotAllowedError(f"endpoint {endpoint!r} is not on the read-only list")
        answer = await asyncio.to_thread(self._fetch, endpoint, body)
        if not isinstance(answer, dict) or answer.get("failed"):
            raise SourceError(f"CRCON could not answer {endpoint}")
        return answer.get("result")

    def _fetch(self, endpoint: str, body: dict[str, Any] | None) -> Any:
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + endpoint, data, headers)
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                payload = response.read()
        except urllib.error.HTTPError as error:
            raise _refused(error.code, endpoint) from None
        except (urllib.error.URLError, OSError) as error:
            raise SourceError(f"cannot reach CRCON: {type(error).__name__}") from None
        try:
            return json.loads(payload)
        except ValueError:
            raise SourceError(f"CRCON sent a broken answer for {endpoint}") from None


def _refused(status: int, endpoint: str) -> SourceError:
    if status == 401:
        return SourceAuthError("CRCON rejected the token")
    if status == 403:
        return SourceAuthError(f"the CRCON token may not use {endpoint}")
    if 300 <= status < 400:
        return SourceError("CRCON redirects elsewhere: give its final address")
    return SourceError(f"CRCON refused {endpoint} (status {status})")


class CrconSource:
    """Polls players, game state and log through CRCON, at the pace R3 found it can bear.

    Players are read on every frame. The game state is read every five seconds, and its
    clocks are moved on in between; the log every three.
    """

    def __init__(
        self,
        url: str,
        token: str,
        *,
        clock: Callable[[], float] = time.monotonic,
        catalog: Catalog | None = None,
    ) -> None:
        self._api = CrconApi(url, token)
        self._clock = clock
        self._catalog = catalog or load_catalog()
        self._started: float | None = None
        self._busy = asyncio.Lock()
        self._watch = FrameWatch()
        self._log = LogPoller(quiet_start=True)
        self._gamestate: tuple[Session, float] | None = None
        self._last_log: float | None = None
        self._catch_up = False

    def __repr__(self) -> str:
        return f"CrconSource({self._api.base!r})"

    async def __aenter__(self) -> Self:
        await self.connect()
        return self

    async def __aexit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        pass  # every call is a request of its own, nothing stays open

    async def connect(self) -> None:
        """Check that this CRCON can serve the match and that the token may read it."""
        text = await self._api.call("get_version")
        version = parse_version(str(text))
        if version is None or version < OLDEST:
            raise SourceAuthError(f"CRCON {text} is too old: 11.6.0 or newer is needed")
        if version in BROKEN:
            raise SourceAuthError(f"CRCON {text} sends broken player data: please update it")
        rights = await self._api.call("get_own_user_permissions")
        if not isinstance(rights, dict):
            raise SourceError("CRCON sent an unexpected answer about the token")
        if missing := missing_permissions(rights):
            raise SourceAuthError(f"the CRCON token lacks {', '.join(missing)}")
        if can_do_more(rights):
            log.warning("the CRCON token can change the server; a view-only one is safer")

    async def read_frame(self) -> Frame:
        """The players with the game state; `t` counts from the first read."""
        async with self._busy:
            session = await self._session()
            players = await self._api.call("get_detailed_players")
        frame = Frame.build(
            t=self._elapsed_ms(self._clock()),
            session=session,
            players=parse_players(players if isinstance(players, dict) else {}, self._catalog),
        )
        self._watch.add(frame)
        return frame

    async def read_events(self) -> list[AnyEvent]:
        """New log events, each delivered once, oldest first, and what the frames tell."""
        async with self._busy:
            logged = await self._poll_log()
        return sorted([*self._watch.with_units(logged), *self._watch.derived()], key=lambda e: e.t)

    async def _session(self) -> Session:
        now = self._clock()
        if self._gamestate is None or now - self._gamestate[1] >= GAMESTATE_PERIOD:
            data = await self._api.call("get_gamestate")
            self._gamestate = (parse_gamestate(data if isinstance(data, dict) else {}), now)
        session, read_at = self._gamestate
        passed = int(now - read_at)
        return dataclasses.replace(
            session,
            match_time=session.match_time + passed,
            remaining_time=max(session.remaining_time - passed, 0),
        )

    async def _poll_log(self) -> list[AnyEvent]:
        now = self._clock()
        if self._last_log is not None and now - self._last_log < LOG_PERIOD:
            return []
        lines = CATCH_UP_LINES if self._catch_up else LOG_LINES
        self._catch_up = True  # stays set if the call below fails
        answer = await self._api.call("get_recent_logs", {"start": 0, "end": lines})
        self._catch_up = False
        self._last_log = now
        logs = answer.get("logs") if isinstance(answer, dict) else None
        # Newest first in CRCON; the raw line is what the game wrote, so RCON's parsing fits.
        entries = [
            {"message": line.get("raw", "")}
            for line in reversed(logs or [])
            if isinstance(line, dict)
        ]
        return self._log.accept(entries, now, self._elapsed_ms(now))

    def _elapsed_ms(self, now: float) -> int:
        self._started = now if self._started is None else self._started
        return round((now - self._started) * 1000)
