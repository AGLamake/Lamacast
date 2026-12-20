"""The observation session: reads a source, analyses, records and hands updates to subscribers."""

import asyncio
import contextlib
import dataclasses
import logging

from lamacast.model import AnyEvent, Frame
from lamacast.service.pacing import LivePacing, Pacing
from lamacast.service.recorder import BackgroundRecorder
from lamacast.service.update import Analyzer, Update
from lamacast.sources import Source, SourceAuthError, SourceEndedError, SourceError

log = logging.getLogger(__name__)
QUEUE_SIZE = 1000


class Subscription[T]:
    """A stream of items to iterate with `async for`; it ends when the publisher ends it.

    A subscriber that falls more than `maxsize` behind loses its oldest items, counted in
    `dropped`, so one slow client cannot hold the others up.
    """

    def __init__(self, maxsize: int = QUEUE_SIZE) -> None:
        self._queue: asyncio.Queue[T | None] = asyncio.Queue(maxsize)
        self.dropped = 0

    def __aiter__(self) -> "Subscription[T]":
        return self

    async def __anext__(self) -> T:
        item = await self._queue.get()
        if item is None:
            self._queue.put_nowait(None)  # whoever asks again also hears the end
            raise StopAsyncIteration
        return item

    def deliver(self, item: T | None) -> None:
        if self._queue.full():
            self._queue.get_nowait()
            self.dropped += 1
        self._queue.put_nowait(item)


class ObservationSession:
    """Source -> analysis -> subscribers, with an optional recording written in the background.

    The same loop serves a live server and a recording: only the source and the pacing differ.
    """

    def __init__(
        self,
        source: Source,
        *,
        recorder: BackgroundRecorder | None = None,
        analyzer: Analyzer | None = None,
        pacing: Pacing | None = None,
        retry_delay: float = 2.0,
        max_failures: int = 5,
    ) -> None:
        self._source = source
        self._recorder = recorder
        self._analyzer = analyzer or Analyzer()
        self._pacing = pacing or LivePacing()
        self._retry_delay = retry_delay
        self._max_failures = max_failures
        self._subscriptions: list[Subscription[Update]] = []
        self._stopping = asyncio.Event()
        self.reason: str | None = None

    def subscribe(self, maxsize: int = QUEUE_SIZE) -> Subscription[Update]:
        """Updates from now on; subscribe before `run` to get all of them."""
        subscription = Subscription[Update](maxsize)
        self._subscriptions.append(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription[Update]) -> None:
        """Stop delivering to the subscription and end it."""
        if subscription in self._subscriptions:
            self._subscriptions.remove(subscription)
            subscription.deliver(None)

    def stop(self) -> None:
        """Finish the step in progress, write the recording to its end and stop `run`."""
        self._stopping.set()

    async def run(self) -> None:
        """Run until the source ends, `stop` is called or the source fails for good."""
        if self._recorder:
            self._recorder.start()
        reason = "match"
        try:
            await self._loop()
            if self._stopping.is_set():
                reason = "stopped"
        except BaseException:
            reason = "error"
            raise
        finally:
            await asyncio.shield(self._finish(reason))

    async def _loop(self) -> None:
        previous: Frame | None = None
        failures = 0
        while not await self._wait(self._pacing.before_read()):
            try:
                frame, events = await self._read(previous)
            except SourceEndedError:
                return
            except SourceAuthError:
                raise
            except SourceError as error:
                failures += 1
                log.warning("source failed (%d of %d): %s", failures, self._max_failures, error)
                if failures >= self._max_failures:
                    raise
                await self._wait(self._retry_delay)
                continue
            failures = 0
            if await self._wait(self._pacing.before_publish(previous, frame)):
                return
            await self._publish(frame, events)
            previous = frame

    async def _read(self, previous: Frame | None) -> tuple[Frame, list[AnyEvent]]:
        frame = await self._source.read_frame()
        events = await self._source.read_events()
        return frame, place_events(events, previous, frame)

    async def _publish(self, frame: Frame, events: list[AnyEvent]) -> None:
        update = self._analyzer.step(frame, events)
        if self._recorder:
            await self._recorder.submit(frame, events)
        for subscription in self._subscriptions:
            subscription.deliver(update)

    async def _wait(self, seconds: float) -> bool:
        """Sleep, but wake at once on `stop`; True means the session is stopping."""
        if seconds > 0:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stopping.wait(), seconds)
        else:
            # A recording played flat out never waits on anything, so give way here,
            # or clients could not even connect until the replay is over.
            await asyncio.sleep(0)
        return self._stopping.is_set()

    async def _finish(self, reason: str) -> None:
        self.reason = reason
        if self._recorder:
            await self._recorder.close(reason)
        for subscription in self._subscriptions:
            subscription.deliver(None)


def place_events(events: list[AnyEvent], previous: Frame | None, frame: Frame) -> list[AnyEvent]:
    """Put each event into the interval of the frame that brought it.

    A recording hands out an event with the first frame at or after its time, so the live
    stream must name the same frame, or a replay would group events differently.
    """
    earliest = min(previous.t + 1, frame.t) if previous else 0
    return [dataclasses.replace(event, t=min(max(event.t, earliest), frame.t)) for event in events]
