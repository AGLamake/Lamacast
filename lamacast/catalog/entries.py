"""Catalog entries: plain immutable records read from catalog.json."""

from dataclasses import dataclass

from lamacast.model import GameMode, Side


@dataclass(frozen=True, slots=True)
class GameMap:
    """A battlefield; `allies` and `axis` are faction short names."""

    id: str
    name: str
    pretty_name: str
    short_name: str
    tag: str
    allies: str
    axis: str
    orientation: str
    allies_direction: str


@dataclass(frozen=True, slots=True)
class Objective:
    """A capture point: centre of the hard zone in world centimetres and its radius."""

    id: str
    name: str
    x: int
    y: int
    z: int
    radius: int


@dataclass(frozen=True, slots=True)
class Layout:
    """Grid of the map and the objectives of each row (sector), from one side to the other."""

    columns: int
    rows: int
    cell_cm: tuple[float, float]
    offset_cm: tuple[float, float]
    sectors: tuple[tuple[Objective, ...], ...]


@dataclass(frozen=True, slots=True)
class Layer:
    """A map in one mode, time of day and weather; `attacker` is set in Offensive only."""

    id: str
    map_id: str
    mode: GameMode
    time_of_day: str
    weather: str
    attacker: Side | None
    layout: Layout


@dataclass(frozen=True, slots=True)
class Faction:
    id: int
    name: str
    short_name: str
    side: Side


@dataclass(frozen=True, slots=True)
class Role:
    id: int
    name: str
    pretty_name: str
    kind: str
    squad_leader: bool
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Loadout:
    """A set of equipment for a role, such as "Point Man"."""

    name: str


@dataclass(frozen=True, slots=True)
class Vehicle:
    id: str
    name: str
    kind: str


@dataclass(frozen=True, slots=True)
class Weapon:
    """What a kill-feed line names; `known` is False for ids missing from the catalog."""

    id: str
    name: str
    kind: str
    vehicle: str | None = None
    known: bool = True
