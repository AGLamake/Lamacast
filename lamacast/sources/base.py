"""What every data source offers, live or from a file."""

from typing import Protocol

from lamacast.model import AnyEvent, Frame


class Source(Protocol):
    """Frames and events in the order they happened; failures are `SourceError`."""

    async def read_frame(self) -> Frame: ...

    async def read_events(self) -> list[AnyEvent]: ...
