"""Lookup of game data; the data itself is generated from hllrcon by scripts/gen_catalog.py.

names.json next to it holds the translations of the names, made by scripts/gen_names.py.
"""

import json
from dataclasses import dataclass
from functools import cache, cached_property
from importlib import resources
from typing import Any

from lamacast.catalog.entries import (
    Faction,
    GameMap,
    Layer,
    Layout,
    Loadout,
    Objective,
    Role,
    Vehicle,
    Weapon,
)
from lamacast.model import GameMode, Side


@dataclass(frozen=True)
class Catalog:
    """All game data. Ids are matched ignoring case, as the server is not consistent about it."""

    maps: tuple[GameMap, ...]
    layers: tuple[Layer, ...]
    factions: tuple[Faction, ...]
    roles: tuple[Role, ...]
    loadouts: tuple[Loadout, ...]
    weapons: tuple[Weapon, ...]
    vehicles: tuple[Vehicle, ...]

    def game_map(self, map_id: str) -> GameMap | None:
        return self._maps.get(map_id.lower())

    def layer(self, layer_id: str) -> Layer | None:
        return self._layers.get(layer_id.lower())

    def layers_of(self, mode: GameMode) -> tuple[Layer, ...]:
        return tuple(layer for layer in self.layers if layer.mode is mode)

    def faction(self, key: int | str) -> Faction | None:
        """Find by number, short name ("US") or full name ("United States")."""
        if isinstance(key, int):
            return next((f for f in self.factions if f.id == key), None)
        return self._factions_short.get(key.lower()) or self._factions_full.get(key.lower())

    def role(self, key: int | str) -> Role | None:
        """Find by number or name; "Antitank" from old recordings finds "AntiTank"."""
        if isinstance(key, int):
            return next((r for r in self.roles if r.id == key), None)
        return self._roles.get(key.lower())

    def loadout(self, name: str) -> Loadout | None:
        return self._loadouts.get(name.lower())

    def vehicle(self, vehicle_id: str) -> Vehicle | None:
        return self._vehicles.get(vehicle_id.lower())

    def weapon(self, weapon_id: str) -> Weapon:
        """The weapon of a kill-feed line; an unlisted one comes back as is, with known=False."""
        found = self._weapons.get(weapon_id.lower())
        return found or Weapon(id=weapon_id, name=weapon_id, kind="Unknown", known=False)

    @cached_property
    def _maps(self) -> dict[str, GameMap]:
        return {m.id.lower(): m for m in self.maps}

    @cached_property
    def _layers(self) -> dict[str, Layer]:
        return {layer.id.lower(): layer for layer in self.layers}

    @cached_property
    def _factions_short(self) -> dict[str, Faction]:
        return {f.short_name.lower(): f for f in self.factions}

    @cached_property
    def _factions_full(self) -> dict[str, Faction]:
        return {f.name.lower(): f for f in self.factions}

    @cached_property
    def _roles(self) -> dict[str, Role]:
        return {name.lower(): r for r in self.roles for name in (r.name, *r.aliases)}

    @cached_property
    def _loadouts(self) -> dict[str, Loadout]:
        return {loadout.name.lower(): loadout for loadout in self.loadouts}

    @cached_property
    def _vehicles(self) -> dict[str, Vehicle]:
        return {v.id.lower(): v for v in self.vehicles}

    @cached_property
    def _weapons(self) -> dict[str, Weapon]:
        return {w.id.lower(): w for w in self.weapons}


def _objective(data: dict[str, Any]) -> Objective:
    x, y, z = data["pos"]
    return Objective(data["id"], data["name"], x, y, z, data["radius"])


def _layout(data: dict[str, Any]) -> Layout:
    columns, rows = data["grid"]
    cell_width, cell_height = data["cell_cm"]
    offset_x, offset_y = data["offset_cm"]
    return Layout(
        columns=columns,
        rows=rows,
        cell_cm=(cell_width, cell_height),
        offset_cm=(offset_x, offset_y),
        sectors=tuple(tuple(_objective(o) for o in sector) for sector in data["sectors"]),
    )


def _layer(data: dict[str, Any]) -> Layer:
    attacker = data["attacker"]
    return Layer(
        id=data["id"],
        map_id=data["map"],
        mode=GameMode(data["mode"]),
        time_of_day=data["time"],
        weather=data["weather"],
        attacker=None if attacker is None else Side(attacker),
        layout=_layout(data["layout"]),
    )


def _role(data: dict[str, Any]) -> Role:
    return Role(**{**data, "aliases": tuple(data["aliases"])})


def _weapon(data: dict[str, Any]) -> Weapon:
    return Weapon(data["id"], data["name"], data["kind"], data.get("vehicle"))


@cache
def load_catalog() -> Catalog:
    """Read the bundled catalog once."""
    text = resources.files("lamacast.catalog").joinpath("catalog.json").read_text("utf-8")
    data = json.loads(text)
    return Catalog(
        maps=tuple(GameMap(**m) for m in data["maps"]),
        layers=tuple(_layer(layer) for layer in data["layers"]),
        factions=tuple(
            Faction(f["id"], f["name"], f["short_name"], Side(f["side"])) for f in data["factions"]
        ),
        roles=tuple(_role(r) for r in data["roles"]),
        loadouts=tuple(Loadout(**loadout) for loadout in data["loadouts"]),
        weapons=tuple(_weapon(w) for w in data["weapons"]),
        vehicles=tuple(Vehicle(**v) for v in data["vehicles"]),
    )
