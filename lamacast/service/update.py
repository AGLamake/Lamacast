"""One step of the stream: a frame, its events and what the analysis makes of them."""

from dataclasses import dataclass

from lamacast.analysis import (
    ActivePoints,
    ActiveTracker,
    Spawn,
    SpawnTracker,
    Stats,
    Vehicle,
    detect_vehicles,
    side_stats,
)
from lamacast.catalog import Catalog, load_catalog
from lamacast.model import AnyEvent, Frame, Side


@dataclass(frozen=True, slots=True)
class Update:
    """What subscribers receive, the same for a live server and for a recording."""

    frame: Frame
    events: tuple[AnyEvent, ...]
    spawns: tuple[Spawn, ...]
    vehicles: tuple[Vehicle, ...]
    active_points: ActivePoints
    allies: Stats
    axis: Stats


class Analyzer:
    """Adds the analysis to frames fed in time order. It remembers the points found so far."""

    def __init__(self, catalog: Catalog | None = None) -> None:
        self._catalog = catalog or load_catalog()
        self._spawns = SpawnTracker()
        self._active = ActiveTracker(self._catalog)

    def step(self, frame: Frame, events: list[AnyEvent]) -> Update:
        self._spawns.feed(frame)
        self._active.feed(frame)
        return Update(
            frame=frame,
            events=tuple(events),
            spawns=self._spawns.timeline().at(frame.t),
            vehicles=detect_vehicles(frame.players, self._catalog),
            active_points=self._active.timeline().at(frame.t),
            allies=side_stats(frame.players, Side.ALLIES),
            axis=side_stats(frame.players, Side.AXIS),
        )
