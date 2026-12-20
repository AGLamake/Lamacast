"""Shares one observation session with clients that join and leave while it runs."""

from lamacast.model import AnyEvent
from lamacast.service import protocol
from lamacast.service.session import ObservationSession, Subscription
from lamacast.service.update import Update

CLIENT_QUEUE = 120  # updates a client may lag behind before it is sent a snapshot instead


class StreamHub:
    """Keeps the latest update and every event of the session, and fans updates out as text.

    Each update is encoded once, whatever the number of clients. A client that joins late, or
    falls more than `client_queue` updates behind, starts over from a snapshot.
    """

    def __init__(self, session: ObservationSession, client_queue: int = CLIENT_QUEUE) -> None:
        self._session = session
        self._updates = session.subscribe()
        self._client_queue = client_queue
        self._clients: set[Subscription[str]] = set()
        self._latest: Update | None = None
        self._events: list[AnyEvent] = []
        self.ended = False

    @property
    def reason(self) -> str:
        """Why the session ended: match, stopped or error."""
        return self._session.reason or "error"

    async def run(self) -> None:
        """Pass the session on to the clients until it ends."""
        async for update in self._updates:
            self._latest = update
            self._events.extend(update.events)
            message = protocol.update_message(update)
            for client in self._clients:
                client.deliver(message)
        self.ended = True
        for client in self._clients:
            client.deliver(None)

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
