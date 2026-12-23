"""Shares one observation session with clients that join and leave while it runs."""

import asyncio
from collections import deque

from lamacast.model import AnyEvent, MatchStart
from lamacast.service import protocol
from lamacast.service.session import ObservationSession, Subscription
from lamacast.service.update import Update
from lamacast.service.views import AdminView, View

CLIENT_QUEUE = 120  # updates a client may lag behind before it is sent a snapshot instead


class StreamHub:
    """Keeps the latest update and the events of the match, and fans updates out as text.

    Each update is encoded once, whatever the number of clients. A client that joins late, or
    falls more than `client_queue` updates behind, starts over from a snapshot.

    The view decides what clients see and how late. The hub itself holds nothing else, so
    neither a snapshot nor a late client can get around it. A session may feed several hubs.
    """

    def __init__(
        self,
        session: ObservationSession,
        client_queue: int = CLIENT_QUEUE,
        view: View | None = None,
    ) -> None:
        self._session = session
        self._view = view or AdminView()
        self._updates = session.subscribe()
        self._client_queue = client_queue
        self._clients: set[Subscription[str]] = set()
        self._latest: Update | None = None
        self._events: list[AnyEvent] = []
        self.ended = False

    @property
    def view_name(self) -> str:
        return self._view.name

    @property
    def reason(self) -> str:
        """Why the session ended: match, stopped or error."""
        return self._session.reason or "error"

    async def run(self) -> None:
        """Pass the session on to the clients until it ends.

        A delayed stream plays out what it still holds, unless the session was stopped.
        """
        try:
            await self._relay()
        finally:
            self.ended = True
            for client in self._clients:
                client.deliver(None)

    async def _relay(self) -> None:
        now = asyncio.get_running_loop().time
        held: deque[tuple[float, Update]] = deque()  # (when to send, what)
        while True:
            while held and held[0][0] <= now():
                self._send(held.popleft()[1])
            try:
                async with asyncio.timeout_at(held[0][0] if held else None):
                    update = await anext(self._updates)
            except TimeoutError:
                continue
            except StopAsyncIteration:
                break
            held.append((now() + self._view.delay, self._view.show(update)))
        if self._session.reason == "stopped":
            return
        for due, update in held:
            await asyncio.sleep(due - now())
            self._send(update)

    def _send(self, update: Update) -> None:
        if self._starts_match(update):
            self._events.clear()
        self._latest = update
        self._events.extend(update.events)
        message = protocol.update_message(update)
        for client in self._clients:
            client.deliver(message)

    def _starts_match(self, update: Update) -> bool:
        """A live server goes on from match to match; a snapshot holds only the current one."""
        if any(isinstance(event, MatchStart) for event in update.events):
            return True
        previous = self._latest
        return (
            previous is not None
            and previous.frame.session.map_name != update.frame.session.map_name
        )

    def join(self) -> tuple[str | None, Subscription[str]]:
        """A snapshot of the state so far (None before the first update) and the updates after it.

        Both are taken at once, so the subscription starts exactly where the snapshot ends.
        """
        subscription = Subscription[str](self._client_queue)
        if self.ended:
            subscription.deliver(None)
        self._clients.add(subscription)
        state = protocol.snapshot(self._latest, self._events) if self._latest else None
        return state, subscription

    def leave(self, subscription: Subscription[str]) -> None:
        self._clients.discard(subscription)
