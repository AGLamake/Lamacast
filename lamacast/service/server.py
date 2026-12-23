"""The stream over WebSocket at `/stream`, for the app window, the web UI and other clients.

The app window also loads the web UI itself from here.
"""

import asyncio
import contextlib
import hmac
import ipaddress
import logging
from collections.abc import Awaitable, Callable, Iterable, Mapping
from http import HTTPStatus
from types import TracebackType
from typing import Self
from urllib.parse import parse_qs, unquote, urlsplit

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosed, ConnectionClosedError
from websockets.http11 import Request, Response

from lamacast.service import protocol
from lamacast.service.files import File, StaticFiles
from lamacast.service.hub import StreamHub

log = logging.getLogger(__name__)
Handler = Callable[[ServerConnection], Awaitable[None]]
PATH = "/stream"
DEFAULT_PORT = 7790
CLOSE_GRACE = 2.0  # seconds clients get to receive the end of the stream


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class StreamServer:
    """Serves a hub to WebSocket clients; use as `async with`.

    Any program on the computer, and any web page open in a browser, can reach a local port.
    So on a loopback address the Host header must name it (against DNS rebinding), browsers
    are let in only from `origins` and the server itself, and with a `token` every client
    must bring it as `?token=`.

    Without a hub there is no stream, only `files`; those are not secret and need no token.
    `private` files and the other `sockets` are guarded like the stream. The hub may be
    swapped while serving: clients that join later get the new one.
    """

    def __init__(
        self,
        hub: StreamHub | None,
        source: str,
        *,
        host: str = "127.0.0.1",
        port: int = DEFAULT_PORT,
        token: str | None = None,
        origins: Iterable[str] = (),
        files: StaticFiles | None = None,
        private: StaticFiles | None = None,
        sockets: Mapping[str, Handler] | None = None,
    ) -> None:
        self.hub = hub
        self._source = source
        self._host = host
        self._port = port
        self._token = token
        self._origins = {origin.rstrip("/") for origin in origins}
        self._files = files
        self._private = private
        self._sockets = dict(sockets or {})
        self._own_hosts: set[str] = set()
        self._server: Server | None = None
        self._handlers: set[asyncio.Task[None]] = set()

    @property
    def port(self) -> int:
        """The port listened on; the one the system chose when asked for port 0."""
        assert self._server is not None
        return int(self._server.sockets[0].getsockname()[1])

    @property
    def page(self) -> str:
        """The address of the web UI, if `files` serve it."""
        host = f"[{self._host}]" if ":" in self._host else self._host
        return f"http://{host}:{self.port}/"

    @property
    def url(self) -> str:
        host = f"[{self._host}]" if ":" in self._host else self._host
        query = f"?token={self._token}" if self._token else ""
        return f"ws://{host}:{self.port}{PATH}{query}"

    async def __aenter__(self) -> Self:
        self._server = await serve(
            self._handle,
            self._host,
            self._port,
            process_request=self._check,
            max_size=4096,  # clients send nothing that matters
            server_header=None,
        )
        port = self.port
        self._own_hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        return self

    async def __aexit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()

    async def close(self) -> None:
        """Let clients read the end of the stream if it has ended, then close every connection."""
        if self._handlers and self.hub and self.hub.ended:
            await asyncio.wait(self._handlers, timeout=CLOSE_GRACE)
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    def _check(self, connection: ServerConnection, request: Request) -> Response | None:
        url = urlsplit(request.path)
        if is_loopback(self._host) and request.headers.get("Host") not in self._own_hosts:
            return connection.respond(HTTPStatus.FORBIDDEN, "Unknown host\n")
        path = unquote(url.path)
        guarded = (path == PATH and self.hub is not None) or path in self._sockets
        private = self._private.get(path) if self._private and not guarded else None
        if not guarded and private is None:
            return self._file(connection, self._files.get(path) if self._files else None)
        origin = request.headers.get("Origin")
        if origin is not None and not self._origin_allowed(origin):
            return connection.respond(HTTPStatus.FORBIDDEN, "Origin not allowed\n")
        if self._token and not self._token_matches(parse_qs(url.query).get("token", [""])[0]):
            return connection.respond(HTTPStatus.UNAUTHORIZED, "Token required\n")
        return self._file(connection, private) if private else None

    def _file(self, connection: ServerConnection, file: File | None) -> Response:
        if file is None:
            return connection.respond(HTTPStatus.NOT_FOUND, "Not found\n")
        headers = Headers(
            {
                "Content-Type": file.content_type,
                "Content-Length": str(len(file.body)),
                "Cache-Control": file.cache,
                "X-Content-Type-Options": "nosniff",
            }
        )
        return Response(HTTPStatus.OK, "OK", headers, file.body)

    def _origin_allowed(self, origin: str) -> bool:
        own = {f"http://{host}" for host in self._own_hosts}
        return origin in own or origin in self._origins

    def _token_matches(self, given: str) -> bool:
        assert self._token is not None
        return hmac.compare_digest(given.encode(), self._token.encode())

    async def _handle(self, connection: ServerConnection) -> None:
        task = asyncio.current_task()
        assert task is not None
        self._handlers.add(task)
        assert connection.request is not None
        handler = self._sockets.get(unquote(urlsplit(connection.request.path).path))
        if handler:
            try:
                with contextlib.suppress(ConnectionClosed):
                    await handler(connection)
            finally:
                self._handlers.discard(task)
            return
        assert self.hub is not None
        feeder = asyncio.create_task(self._feed(connection, self.hub))
        try:
            # The stream takes no messages, but reading is how a client leaving is noticed.
            with contextlib.suppress(ConnectionClosedError):  # it may leave without a goodbye
                async for _ in connection:
                    pass
        finally:
            feeder.cancel()
            with contextlib.suppress(asyncio.CancelledError, ConnectionClosed):
                await feeder
            self._handlers.discard(task)

    async def _feed(self, connection: ServerConnection, hub: StreamHub) -> None:
        try:
            await connection.send(protocol.hello(self._source, hub.view_name))
            while not await self._send_from_snapshot(connection, hub):
                log.info("client fell behind, sending a snapshot")
            await connection.send(protocol.end(hub.reason))
        finally:
            await connection.close()

    async def _send_from_snapshot(self, connection: ServerConnection, hub: StreamHub) -> bool:
        """Send the state and then the updates; False if the client fell behind and lost some."""
        state, updates = hub.join()
        try:
            if state:
                await connection.send(state)
            async for message in updates:
                if updates.dropped:
                    return False
                await connection.send(message)
            return True
        finally:
            hub.leave(updates)
