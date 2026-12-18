"""How fast the stream runs: once an interval for a live server, at recorded speed for a file."""

from typing import Protocol

from lamacast.model import Frame


class Pacing(Protocol):
    def before_read(self) -> float:
        """Seconds to wait before asking the source for the next frame."""
        ...

    def before_publish(self, previous: Frame | None, frame: Frame) -> float:
        """Seconds to hold a frame that was just read before handing it out."""
        ...


class LivePacing:
    """Ask the server every `interval` seconds and hand data out as soon as it arrives."""

    def __init__(self, interval: float = 1.0) -> None:
        self.interval = interval
        self._asked = False

    def before_read(self) -> float:
        delay = self.interval if self._asked else 0.0
        self._asked = True
        return delay

    def before_publish(self, previous: Frame | None, frame: Frame) -> float:
        return 0.0


class ReplayPacing:
    """Keep the gaps between frames of the recording, `speed` times faster; 0 means no waiting."""

    def __init__(self, speed: float = 1.0) -> None:
        self.speed = speed

    def before_read(self) -> float:
        return 0.0

    def before_publish(self, previous: Frame | None, frame: Frame) -> float:
        if previous is None or self.speed <= 0:
            return 0.0
        return max(frame.t - previous.t, 0) / 1000 / self.speed
