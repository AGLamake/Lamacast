"""The core of the app: the local server and what the window controls, on a thread of their own.

The window needs the main thread, so asyncio lives here, and closing the window comes in
as `stop()` from that other thread.
"""

import asyncio
import contextlib
import logging
import secrets
import threading
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from pathlib import Path

from lamacast.app.control import Control
from lamacast.connections import ConnectionStore
from lamacast.service import StreamHub, StreamServer
from lamacast.service.files import StaticFiles
from lamacast.service.server import DEFAULT_PORT

log = logging.getLogger(__name__)
START_TIMEOUT = 60.0  # connecting to a game server may take a while
STOP_TIMEOUT = 30.0

Opening = Callable[[Control], Awaitable[object]]


class Core:
    """Serves the UI, its `/control` socket, the stream of the server watched and the recordings.

    Recordings go to `recordings`, and the window may open them from `/recordings/`.
    """

    def __init__(
        self,
        files: StaticFiles,
        store: ConnectionStore,
        recordings: Path,
        *,
        port: int = DEFAULT_PORT,
    ) -> None:
        self.token = secrets.token_urlsafe(24)
        self.page = ""
        self._files = files
        self._store = store
        self._recordings = recordings
        self._port = port
        self._control: Control | None = None
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stopping: asyncio.Event | None = None
        self._thread = threading.Thread(target=self._run, name="lamacast-core")
        self._opening: Opening | None = None

    @property
    def recording(self) -> bool:
        return bool(self._control and self._control.recording)

    def start(self, opening: Opening | None = None) -> str:
        """Start the core, do `opening` (say, watch a server) and return the address of the UI.

        A failure to start, or of `opening`, is raised here.
        """
        self._opening = opening
        self._thread.start()
        if not self._ready.wait(START_TIMEOUT):
            raise TimeoutError("the core did not start in time")
        if self._error:
            self._thread.join()
            raise self._error
        return self.page

    def stop(self) -> None:
        """Finish the recording, let go of the server and close everything; wait for all of it."""
        if self._loop and self._stopping:
            with contextlib.suppress(RuntimeError):  # the loop has already finished
                self._loop.call_soon_threadsafe(self._stopping.set)
        if self._thread.is_alive():
            self._thread.join(STOP_TIMEOUT)
        if self._thread.is_alive():
            log.error("the core did not stop in %s s", STOP_TIMEOUT)

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except BaseException as error:
            if self._ready.is_set():
                log.exception("the core failed")
            self._error = error
        finally:
            self._ready.set()

    async def _main(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stopping = asyncio.Event()
        self._recordings.mkdir(parents=True, exist_ok=True)
        async with AsyncExitStack() as stack:
            server: StreamServer | None = None

            def show(hub: StreamHub | None) -> None:
                assert server is not None
                server.hub = hub

            control = Control(self._store, self._recordings, show)
            server = await self._listen(stack, control)
            self._control = control
            try:
                if self._opening:
                    await self._opening(control)
                self.page = server.page
                self._ready.set()
                await self._stopping.wait()
            finally:
                await control.close()

    async def _listen(self, stack: AsyncExitStack, control: Control) -> StreamServer:
        """The usual port keeps the address, and with it the settings the UI saved; else any."""
        try:
            return await stack.enter_async_context(self._server(control, self._port))
        except OSError as error:
            log.info("port %s is taken (%s), using another", self._port, error)
            return await stack.enter_async_context(self._server(control, 0))

    def _server(self, control: Control, port: int) -> StreamServer:
        return StreamServer(
            None,
            "live",
            port=port,
            token=self.token,
            files=self._files,
            private=StaticFiles({"/recordings/": self._recordings}),
            sockets={"/control": control.serve},
        )
