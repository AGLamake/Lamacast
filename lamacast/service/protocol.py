"""Messages of the stream protocol (docs/protocol.md) as JSON text."""

import json
from collections.abc import Iterable
from typing import Any

from lamacast import __version__
from lamacast.analysis import Spawn, Stats, Vehicle
from lamacast.model import AnyEvent, event_to_dict, frame_to_dict
from lamacast.model.codec import Json, score_to_dict
from lamacast.service.update import Update

PROTOCOL_VERSION = 1


def encode(message: Json) -> str:
    return json.dumps(message, ensure_ascii=False, separators=(",", ":"))


def hello(source: str, view: str) -> str:
    return encode(
        {
            "type": "hello",
            "protocol": PROTOCOL_VERSION,
            "app": __version__,
            "source": source,
            "view": view,
        }
    )


def update_message(update: Update) -> str:
    return encode({"type": "update", **state(update, update.events)})


def snapshot(update: Update, events: Iterable[AnyEvent]) -> str:
    """The latest state with every event so far; the client starts over from it."""
    return encode({"type": "snapshot", **state(update, events)})


def end(reason: str) -> str:
    return encode({"type": "end", "reason": reason})


def state(update: Update, events: Iterable[AnyEvent]) -> Json:
    return {
        "frame": frame_to_dict(update.frame),
        "events": [event_to_dict(event) for event in events],
        "spawns": [spawn_to_dict(spawn) for spawn in update.spawns],
        "vehicles": [vehicle_to_dict(vehicle) for vehicle in update.vehicles],
        "active_points": list(update.active_points),
        "allies": stats_to_dict(update.allies),
        "axis": stats_to_dict(update.axis),
    }


def spawn_to_dict(spawn: Spawn) -> Json:
    return {
        "x": round(spawn.x),
        "y": round(spawn.y),
        "side": spawn.side.value,
        "kind": spawn.kind.value,
        "last_seen": spawn.last_seen,
        "count": spawn.count,
        "unit": spawn.unit,
        "units": sorted(spawn.units),
    }


def vehicle_to_dict(vehicle: Vehicle) -> Json:
    return {
        "x": vehicle.x,
        "y": vehicle.y,
        "side": vehicle.side.value,
        "unit": vehicle.unit,
        "kind": vehicle.kind.value,
        "crew": list(vehicle.crew),
    }


def stats_to_dict(stats: Stats) -> dict[str, Any]:
    return {
        "size": stats.size,
        "kills": stats.kills,
        "deaths": stats.deaths,
        "team_kills": stats.team_kills,
        "score": score_to_dict(stats.score),
    }
