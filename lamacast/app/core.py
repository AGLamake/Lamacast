"""The core of the app: the local server and the live session, run on a thread of their own.

The window needs the main thread, so asyncio lives here, and closing the window comes in
as `stop()` from that other thread.
"""

import asyncio
import contextlib
import logging
import secrets
import threading
from contextlib import AbstractAsyncContextManager, AsyncExitStack
from pathlib import Path

from lamacast.cli import match_is_over
from lamacast.recording import RecordingWriter
from lamacast.service import (
    BackgroundRecorder,
    LivePacing,
    ObservationSession,
    StreamHub,
    StreamServer,
    Subscription,
    Update,
)
from lamacast.service.files import StaticFiles
from lamacast.service.server import DEFAULT_PORT
from lamacast.sources import Source

log = logging.getLogger(__name__)
START_TIMEOUT = 60.0  # connecting to a game server may take a while
STOP_TIMEOUT = 30.0


class Core:
    """Serves the UI and, given a source, streams it and records the match into `recording`.

    With a recording the session ends with the match, so that one file holds one match;
    the server stays up, and the window shows that the stream is over.
    """

    def __init__(
        self,
        files: StaticFiles,
        source: AbstractAsyncContextManager[Source] | None = None,
        *,
        interval: float = 1.0,
        recording: Path | None = None,
        port: int = DEFAULT_PORT,
    ) -> None:
        self.token = secrets.token_urlsafe(24)
        self.page = ""
        self.recording = False
        self._files = files
        self._source = source
        self._interval = interval
        self._path = recording
        self._port = port
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stopping: asyncio.Event | None = None
        self._thread = threading.Thread(target=self._run, name="lamacast-core")

    def start(self) -> str:
        """Start the core and return the address of the UI; a failure to start is raised here."""
        self._thread.start()
        if not self._ready.wait(START_TIMEOUT):
            raise TimeoutError("the core did not start in time")
        if self._error:
            self._thread.join()
            raise self._error
        return self.page

    def stop(self) -> None:
        """Stop the session, finish the recording and close the server; wait for all of it."""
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
        async with AsyncExitStack() as stack:
            session = None
            if self._source:
                source = await stack.enter_async_context(self._source)
                session = ObservationSession(
                    source, recorder=self._recorder(), pacing=LivePacing(self._interval)
                )
            hub = StreamHub(session) if session else None
            server = await self._listen(stack, hub)
            self.page = server.page
            self._ready.set()
            if session and hub:
                await self._observe(session, hub)
            await self._stopping.wait()

    def _recorder(self) -> BackgroundRecorder | None:
        if self._path is None:
            return None
        self._path.parent.mkdir(parents=True, exist_ok=True)
        return BackgroundRecorder(RecordingWriter(self._path))

    async def _listen(self, stack: AsyncExitStack, hub: StreamHub | None) -> StreamServer:
        """The usual port keeps the address, and with it the settings the UI saved; else any."""
        try:
            return await stack.enter_async_context(self._server(hub, self._port))
        except OSError as error:
            log.info("port %s is taken (%s), using another", self._port, error)
            return await stack.enter_async_context(self._server(hub, 0))

    def _server(self, hub: StreamHub | None, port: int) -> StreamServer:
        return StreamServer(hub, "live", port=port, token=self.token, files=self._files)

    async def _observe(self, session: ObservationSession, hub: StreamHub) -> None:
        assert self._stopping is not None
        updates = session.subscribe()
        self.recording = self._path is not None
        runner = asyncio.create_task(session.run())
        relay = asyncio.create_task(hub.run())
        watcher = asyncio.create_task(self._end_with_the_match(session, updates))
        stopper = asyncio.create_task(self._stopping.wait())
        try:
            await asyncio.wait({runner, stopper}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            session.stop()
            await runner
            await relay
            watcher.cancel()
            stopper.cancel()
            self.recording = False
            if self._path and self._path.exists():
                log.info("recording saved to %s", self._path)

    async def _end_with_the_match(
        self, session: ObservationSession, updates: Subscription[Update]
    ) -> None:
        if self._path is None:
            return
        first = None
        async for update in updates:
            first = first or update.frame.session.map_name
            if match_is_over(update, first):
                session.stop()
