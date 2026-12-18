"""Vehicles, guessed from crews: players of one squad standing on exactly the same spot."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from lamacast.catalog import Catalog
from lamacast.model import Player, Side


class VehicleKind(StrEnum):
    TRANSPORT = "transport"
    ARMOR = "armor"
    ARTILLERY = "artillery"


@dataclass(frozen=True, slots=True)
class Vehicle:
    """A guessed vehicle: `crew` holds the ids of the players inside."""

    side: Side
    unit: str
    x: int
    y: int
    kind: VehicleKind
    crew: tuple[str, ...]


def detect_vehicles(players: Iterable[Player], catalog: Catalog) -> tuple[Vehicle, ...]:
    """Two or more squad mates at the same coordinates are in one vehicle."""
    groups: dict[tuple[Side, str, int, int], list[Player]] = defaultdict(list)
    for player in players:
        if player.position is None or player.side is Side.NONE or not player.unit:
            continue
        groups[(player.side, player.unit, player.position.x, player.position.y)].append(player)
    return tuple(
        Vehicle(side, unit, x, y, kind_of(crew, catalog), tuple(p.id for p in crew))
        for (side, unit, x, y), crew in groups.items()
        if len(crew) >= 2
    )


def kind_of(crew: list[Player], catalog: Catalog) -> VehicleKind:
    """Tank crews make armor, artillery crews make artillery, anything else is transport."""
    kinds = {role.kind for p in crew if (role := catalog.role(p.role)) is not None}
    if "Armor" in kinds:
        return VehicleKind.ARMOR
    if "Artillery" in kinds:
        return VehicleKind.ARTILLERY
    return VehicleKind.TRANSPORT


def players_inside(vehicles: Iterable[Vehicle]) -> frozenset[str]:
    """Ids of everyone sitting in a vehicle, so the map can draw the vehicle instead."""
    return frozenset(player_id for vehicle in vehicles for player_id in vehicle.crew)
