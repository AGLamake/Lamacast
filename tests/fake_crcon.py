"""A fake CRCON API on localhost whose answers are made from the same game data as the fake RCON.

The game data goes through the changes CRCON makes to it (rcon/utils.py parse_raw_player_info,
rcon/commands.py get_gamestate), so a source reading CRCON can be checked against one reading
the game directly.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import hllrcon

from tests.fake_rcon import read_fixture

VIEW_RIGHTS = ["can_view_detailed_players", "can_view_gamestate", "can_view_recent_logs"]


def crcon_player(raw: dict[str, Any]) -> dict[str, Any]:
    try:
        faction = hllrcon.HLLFaction.by_id(raw["team"])
    except ValueError:
        faction = None
    role = hllrcon.HLLRole.by_id(raw["role"])
    if role is hllrcon.HLLRole.COMMANDER:
        unit = "command"
    else:
        unit = raw["platoon"].lower() if raw["platoon"] else "unassigned"
    stats, score = raw["stats"], raw["scoreData"]
    return {
        "name": raw["name"],
        "player_id": raw["iD"],
        "profile": {"penalty_count": {"KICK": 3}},  # what CRCON knows of the player; not ours
        "faction": faction.short_name.lower() if faction else None,
        "team": faction.team.name.lower() if faction else None,
        "role": role.name.lower(),
        "loadout": raw["loadout"].lower(),
        "level": int(raw["level"]),
        "kills": int(stats["infantryKills"]),
        "deaths": int(stats["deaths"]),
        "team_kills": int(stats["teamKills"]),
        "vehicle_kills": int(stats["vehicleKills"]),
        "vehicles_destroyed": int(stats["vehiclesDestroyed"]),
        "unit_name": unit,
        "combat": int(score["cOMBAT"]),
        "offense": int(score["offense"]),
        "defense": int(score["defense"]),
        "support": int(score["support"]),
        "clan_tag": raw["clanTag"],
        "world_position": raw["worldPosition"],
    }


def crcon_gamestate(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "server_name": session["serverName"],
        "current_map": {"id": session["mapId"], "map": {"id": session["mapName"]}},
        "game_mode": session["gameMode"].lower(),
        "allied_score": session["alliedScore"],
        "axis_score": session["axisScore"],
        "num_allied_players": session["alliedPlayerCount"],
        "num_axis_players": session["axisPlayerCount"],
        "allied_morale": session["alliedMorale"],
        "axis_morale": session["axisMorale"],
        "initial_morale": session["initialMorale"],
        "time_remaining": float(session["remainingMatchTime"]),
        "match_time": session["matchTime"],
        "queue_count": session["queueCount"],
        "max_queue_count": session["maxQueueCount"],
    }


class FakeCrcon:
    """Serves the API over HTTP. Change `players`, `session`, `admin_log`, `version` or `rights`
    to change the answers; `requests` lists (method, endpoint, body) of every call."""

    token = "crcon-secret-token"

    def __init__(self) -> None:
        self.players: dict[str, Any] = read_fixture("players")
        self.session: dict[str, Any] = read_fixture("session")
        self.admin_log: dict[str, Any] = read_fixture("admin_log")
        self.version = "v12.3.0"
        self.rights: dict[str, Any] = {
            "is_superuser": False,
            "permissions": [{"permission": name, "description": ""} for name in VIEW_RIGHTS],
        }
        self.requests: list[tuple[str, str, Any]] = []
        self.status: int | None = None  # answer every call with this status, if set
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def result(self, endpoint: str) -> Any:
        if endpoint == "get_version":
            return self.version
        if endpoint == "get_own_user_permissions":
            return self.rights
        if endpoint == "get_detailed_players":
            players = [crcon_player(p) for p in self.players["players"]]
            return {"players": {p["player_id"]: p for p in players}, "fail_count": 0}
        if endpoint == "get_gamestate":
            return crcon_gamestate(self.session)
        if endpoint == "get_recent_logs":
            lines = [{"raw": e["message"], "action": "?"} for e in self.admin_log["entries"]]
            return {"logs": lines[::-1], "players": [], "actions": []}
        return None

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self._answer(None)

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", 0))
                self._answer(json.loads(self.rfile.read(length)))

            def _answer(self, body: Any) -> None:
                endpoint = self.path.removeprefix("/api/")
                fake.requests.append((self.command, endpoint, body))
                status = fake.status or 200
                if self.headers.get("Authorization") != f"Bearer {fake.token}":
                    status = 401
                result = fake.result(endpoint) if status == 200 else None
                payload = json.dumps(
                    {"result": result, "command": endpoint, "failed": status != 200}
                ).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: Any) -> None:
                pass

        return Handler
