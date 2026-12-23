"""Regenerate lamacast/catalog/catalog.json from the installed hllrcon.

Run it after updating hllrcon: `uv run python scripts/gen_catalog.py`.
"""

import json
from pathlib import Path
from typing import Any

from hllrcon.data import (
    HLLFaction,
    HLLLayer,
    HLLLoadout,
    HLLMap,
    HLLRole,
    HLLVehicle,
    HLLWeapon,
)

OUTPUT = Path(__file__).parent.parent / "lamacast" / "catalog" / "catalog.json"

# Seen in the logs but missing from hllrcon.
EXTRA_WEAPONS = [
    {"id": "M1903 SPRINGFIELD", "name": "M1903 Springfield", "kind": "Bolt Action Rifle"},
    {
        "id": "StuH 43 L/12 [Strumpanzer IV Brummbar]",
        "name": "StuH 43 L/12",
        "kind": "Tank Cannon",
        "vehicle": "Strumpanzer IV Brummbar",
    },
]


# The prototype called the artillery crew roles 15 and 16 by these names.
ROLE_ALIASES = {15: ["ArtilleryEngineer"], 16: ["ArtillerySupport"]}


def side_of(team_id: int) -> str:
    return "allies" if team_id == 1 else "axis"


def dump_map(game_map: HLLMap) -> dict[str, Any]:
    return {
        "id": game_map.id,
        "name": game_map.name,
        "pretty_name": game_map.pretty_name,
        "short_name": game_map.short_name,
        "tag": game_map.tag,
        "allies": game_map.allies.short_name,
        "axis": game_map.axis.short_name,
        "orientation": game_map.orientation.value,
        "allies_direction": game_map.allies_direction.value,
    }


def dump_objective(objective: Any) -> dict[str, Any]:
    zone = objective.hard_capture_zone.shape
    x, y, z = zone.position_cm
    # hllrcon has negative radii for two points; only the size matters.
    return {
        "id": objective.id,
        "name": objective.name,
        "pos": [round(x), round(y), round(z)],
        "radius": round(abs(zone.radius_cm)),
    }


def dump_layout(layer: HLLLayer) -> dict[str, Any]:
    grid = layer.layout.grid
    return {
        "grid": list(grid.size),
        "cell_cm": list(grid.cell_size_cm),
        "offset_cm": list(grid.offset_cm),
        "sectors": [
            [dump_objective(o) for o in sector.objectives] for sector in layer.layout.sectors
        ],
    }


def dump_layer(layer: HLLLayer) -> dict[str, Any]:
    attacker = layer.attacking_team
    return {
        "id": layer.id,
        "map": layer.map.id,
        "mode": layer.game_mode.id,
        "time": layer.time_of_day.value,
        "weather": layer.weather.value,
        "attacker": None if attacker is None else side_of(attacker.id),
        "layout": dump_layout(layer),
    }


def dump_weapon(weapon: HLLWeapon) -> dict[str, Any]:
    return {
        "id": weapon.id,
        "name": weapon.name,
        "kind": weapon.type.value,
        "vehicle": weapon.vehicle_id,
    }


def dump_role(role: HLLRole) -> dict[str, Any]:
    return {
        "id": role.id,
        "name": role.name,
        "pretty_name": role.pretty_name,
        "kind": role.type.value,
        "squad_leader": role.is_squad_leader,
        "aliases": ROLE_ALIASES.get(role.id, []),
    }


def dump_loadouts() -> list[dict[str, Any]]:
    """The game reports a loadout by its name alone, and many roles share one."""
    return [{"name": name} for name in sorted({loadout.name for loadout in HLLLoadout.all()})]


def dump_faction(faction: HLLFaction) -> dict[str, Any]:
    return {
        "id": faction.id,
        "name": faction.name,
        "short_name": faction.short_name,
        "side": side_of(faction.team.id),
    }


def dump_vehicle(vehicle: HLLVehicle) -> dict[str, Any]:
    return {"id": vehicle.id, "name": vehicle.name, "kind": vehicle.type.value}


def build() -> dict[str, Any]:
    return {
        "maps": [dump_map(m) for m in HLLMap.all()],
        "layers": [dump_layer(layer) for layer in HLLLayer.all()],
        "factions": [dump_faction(f) for f in HLLFaction.all()],
        "roles": [dump_role(r) for r in HLLRole.all()],
        "loadouts": dump_loadouts(),
        "weapons": [dump_weapon(w) for w in HLLWeapon.all()] + EXTRA_WEAPONS,
        "vehicles": [dump_vehicle(v) for v in HLLVehicle.all()],
    }


if __name__ == "__main__":
    OUTPUT.write_text(
        json.dumps(build(), separators=(",", ":"), ensure_ascii=False) + "\n", "utf-8"
    )
    print(f"wrote {OUTPUT}")
