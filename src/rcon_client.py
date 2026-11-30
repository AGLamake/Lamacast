import socket
import json
import struct
import base64
import time
import logging
from typing import List, Optional, Any
from dataclasses import dataclass

MAGIC_HEADER_VALUE = 0xDE450508

logger = logging.getLogger(__name__)

ROLE_ID_KEY_MAP = {
    0: "rifleman",
    1: "assault",
    2: "automaticrifleman",
    3: "medic",
    4: "spotter",
    5: "support",
    6: "heavymachinegunner",
    7: "antitank",
    8: "engineer",
    9: "officer",
    10: "sniper",
    11: "crewman",
    12: "tankcommander",
    13: "armycommander",
    14: "artilleryobserver",
    15: "artilleryengineer",
    16: "artillerysupport"
}

@dataclass
class WorldPosition:
    x: float
    y: float
    z: float

    def is_spawned(self) -> bool:
        return self.x != 0 or self.y != 0 or self.z != 0

@dataclass
class Player:
    id: str
    name: str
    clantag: str
    team: str
    unit: str # Platoon
    role: str # Class name
    loadout: str # Specific kit
    role_id: int # Add raw role ID for matching
    level: int # Add level
    kills: int
    deaths: int
    combat_score: int
    offense_score: int
    defense_score: int
    support_score: int
    position: WorldPosition

@dataclass
class SessionInfo:
    server_name: str
    map_name: str
    player_count: int
    team_allied_score: int
    team_axis_score: int
    allied_faction: int = 0
    axis_faction: int = 0
    match_time: str = "0:00:00"

class HLLRconClient:
    def __init__(self, host: str, port: int, password: str):
        self.host = host
        self.port = port
        self.password = password
        self.socket: Optional[socket.socket] = None
        self.xor_key: Optional[bytes] = None
        self.auth_token: str = ""
        self.crcon_ws_url: str = ""
        self.crcon_api_token: str = ""
        self._request_id: int = 0

    def connect(self):
        self.close()
        try:
            logger.info(f"Connecting to {self.host}:{self.port}...")
            self.socket = socket.create_connection((self.host, self.port), timeout=30)
            logger.info("TCP connection established.")
            
            # ServerConnect handshake
            logger.info("Performing handshake...")
            self._handshake()
            
            # Login
            logger.info("Logging in...")
            self._login()
            logger.info("RCON connected successfully.")
            
        except socket.timeout:
            logger.error("Connection timed out (socket timeout)")
            self.close()
            raise
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            self.close()
            raise

    def close(self):
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None
        self.xor_key = None
        self.auth_token = ""
        self._request_id = 0

    def _xor(self, data: bytes) -> bytes:
        if not self.xor_key:
            return data
        
        key_len = len(self.xor_key)
        result = bytearray(len(data))
        for i in range(len(data)):
            result[i] = data[i] ^ self.xor_key[i % key_len]
        return bytes(result)

    def _send(self, command: str, body: Any):
        if not self.socket:
            raise ConnectionError("Not connected")

        # Determine ContentBody
        content_body = body
        if body is not None and not isinstance(body, str):
             content_body = json.dumps(body, separators=(',', ':'))

        payload = {
            "Name": command,
            "AuthToken": self.auth_token,
            "ContentBody": content_body,
            "Version": 2
        }
        
        # Use compact JSON (no spaces)
        json_str = json.dumps(payload, separators=(',', ':'))
        logger.debug(f"Sending payload: {json_str}")
        
        json_bytes = json_str.encode('utf-8')
        xored_bytes = self._xor(json_bytes)
        
        # Prepend Header: Magic (4 bytes) + ID (4 bytes) + Length (4 bytes)
        self._request_id += 1
        header = struct.pack('<III', MAGIC_HEADER_VALUE, self._request_id, len(xored_bytes))
        
        self.socket.sendall(header + xored_bytes)

    def _read(self) -> dict:
        if not self.socket:
            raise ConnectionError("Not connected")

        # Read header: Magic (4 bytes) + ID (4 bytes) + Length (4 bytes) = 12 bytes
        header = self._read_n(12)
        if not header:
            raise ConnectionError("Failed to read header (empty)")
        
        magic, response_id, length = struct.unpack('<III', header)
        if magic != MAGIC_HEADER_VALUE:
            raise ConnectionError(f"Invalid magic header: 0x{magic:08X} (expected 0x{MAGIC_HEADER_VALUE:08X})")
        logger.debug(f"Response ID: {response_id}, Length: {length}")
        
        body = self._read_n(length)
        if not body:
             raise ConnectionError("Failed to read body")
             
        decrypted = self._xor(body)
        decoded = decrypted.decode('utf-8')
        logger.debug(f"Decoded body: {decoded}")
        
        return json.loads(decoded)

    def _read_n(self, n: int) -> bytes:
        data = b''
        while len(data) < n:
            chunk = self.socket.recv(n - len(data))
            if not chunk:
                return b''
            data += chunk
        return data

    def _handshake(self):
        self._request_id = 0 # Reset ID for handshake
        self._send("ServerConnect", None)
        response = self._read()
        
        if response.get("statusCode") != 200:
             raise ConnectionError(f"Handshake failed: {response}")
             
        # ContentBody contains the XOR key (Base64)
        key_b64 = response.get("contentBody", "")
        self.xor_key = base64.b64decode(key_b64)
        logger.debug(f"XOR key established (length: {len(self.xor_key)})")

    def _login(self):
        self._send("Login", self.password)
        response = self._read()
        
        if response.get("statusCode") != 200:
             raise ConnectionError(f"Login failed: {response}")
             
        self.auth_token = response.get("contentBody", "")
        logger.debug(f"Auth token established: {self.auth_token}")

    def get_players(self) -> List[Player]:
        if not self.socket:
            self.connect()
            
        try:
            # Command name is GetServerInformation for Update 18+
            req_body = {"Name": "players", "Value": ""}
            self._send("GetServerInformation", req_body)
            
            response = self._read()
            if response.get("statusCode") != 200:
                logger.error(f"Get players failed: {response}")
                return []
                
            content_json = response.get("contentBody", "{}")
            data = json.loads(content_json)
            
            players = []
            for p_data in data.get("players", []):
                pos_data = p_data.get("worldPosition", {})
                pos = WorldPosition(
                    x=pos_data.get("x", 0.0),
                    y=pos_data.get("y", 0.0),
                    z=pos_data.get("z", 0.0)
                )
                
                # Team mapping based on HLL constants
                team_id = p_data.get("team", 0)
                team_map = {
                    0: "Germany",
                    1: "US",
                    2: "Soviet",
                    3: "Great Britain",
                    4: "DAK",
                    5: "8th Army"
                }
                team = team_map.get(team_id, f"Team {team_id}")
                
                # Extract stats and scores
                stats = p_data.get("stats", {})
                kills = stats.get("infantryKills", 0) + stats.get("vehicleKills", 0)
                deaths = stats.get("deaths", 0)
                
                scores = p_data.get("scoreData", {})
                # cOMBAT is often camelCased with lower c in some RCON versions
                combat = scores.get("combat", 0) or scores.get("cOMBAT", 0)
                offense = scores.get("offense", 0)
                defense = scores.get("defense", 0)
                support = scores.get("support", 0)

                role_id = int(p_data.get("role", -1))
                mapped_role = ROLE_ID_KEY_MAP.get(role_id)
                loadout_val = str(p_data.get("loadout", "Unknown"))
                
                # If role ID is unknown (not in map), use loadout as role name
                if mapped_role:
                    final_role = mapped_role.capitalize()
                else:
                    final_role = loadout_val.capitalize()

                players.append(Player(
                    id=p_data.get("iD", ""),
                    name=p_data.get("name", "").replace("\n", "").replace("\r", "").strip(),
                    clantag=p_data.get("clanTag", "").replace("\n", "").replace("\r", "").strip(),
                    team=team,
                    unit=p_data.get("platoon", "None"),
                    role=final_role,
                    loadout=loadout_val,
                    role_id=int(p_data.get("role", 0)),
                    level=p_data.get("level", 0),
                    kills=kills,
                    deaths=deaths,
                    combat_score=combat,
                    offense_score=offense,
                    defense_score=defense,
                    support_score=support,
                    position=pos
                ))
            
            # Store map name if available in players content
            # HLL RCON returns various keys for map: currentMap, mapName, MapName
            self._current_map_from_players = (
                data.get("currentMap") or 
                data.get("mapName") or 
                data.get("MapName") or 
                data.get("mapId") or 
                ""
            )
            
            return players
            
        except Exception as e:
            logger.error(f"Error getting players: {e}")
            # Try reconnecting once
            try:
                self.connect()
            except:
                pass
            return []

    def get_map(self) -> str:
        # Prioritize GetServerInformation (session) for reliable map name
        if not self.socket:
            try:
                self.connect()
            except:
                return getattr(self, '_current_map_from_players', "")

        try:
            # The session call reliably returns mapName/mapId
            req_body = {"Name": "session", "Value": ""}
            self._send("GetServerInformation", req_body)
            
            response = self._read()
            if response.get("statusCode") == 200:
                content_json = response.get("contentBody", "{}")
                data = json.loads(content_json) if isinstance(content_json, str) else content_json
                
                name = (
                    data.get("MapName") or 
                    data.get("mapName") or 
                    data.get("currentMap") or 
                    data.get("mapId") or 
                    ""
                )
                if name:
                    self._current_map_from_players = name # Sync
                    return name
                
            return getattr(self, '_current_map_from_players', "")
            
        except Exception as e:
            logger.error(f"Error getting map: {e}")
            return getattr(self, '_current_map_from_players', "")

    def get_session_info(self) -> Optional[SessionInfo]:
        if not self.socket:
            try:
                self.connect()
            except:
                return None

        try:
            # 1. Get session info (Map and Scores)
            req_body = {"Name": "session", "Value": ""}
            self._send("GetServerInformation", req_body)
            response = self._read()
            
            if response.get("statusCode") != 200:
                return None
                
            content_json = response.get("contentBody", "{}")
            data = json.loads(content_json) if isinstance(content_json, str) else content_json
            # logger.info(f"SESSION DATA: {data}") # Diagnostic log removed
            
            map_name = data.get("mapId") or data.get("mapName") or ""
            player_count = data.get("playerCount", 0)
            
            # Try to find server name in session data first
            server_name = data.get("serverName") or data.get("name") or ""
            
            # Correct Score and Faction parsing based on server response
            axis_score = data.get("axisScore") if data.get("axisScore") is not None else data.get("teamAxisScore", 0)
            allied_score = data.get("alliedScore") if data.get("alliedScore") is not None else data.get("teamAlliedScore", 0)
            
            axis_faction = data.get("axisFaction") if data.get("axisFaction") is not None else data.get("teamAxisFaction", 0)
            allied_faction = data.get("alliedFaction") if data.get("alliedFaction") is not None else data.get("teamAlliedFaction", 0)

            # 2. Get server info (Server Name) fallback if not in session
            if not server_name:
                server_name = "HLL Server"
                for cmd_name in ["server", "name"]:
                    try:
                        req_body_srv = {"Name": cmd_name, "Value": ""}
                        self._send("GetServerInformation", req_body_srv)
                        srv_response = self._read()
                        if srv_response.get("statusCode") == 200:
                            srv_content = srv_response.get("contentBody", "{}")
                            srv_data = json.loads(srv_content) if isinstance(srv_content, str) else srv_content
                            logger.debug(f"DEBUG: Server data ({cmd_name}): {srv_data}")
                            potential_name = srv_data.get("serverName") or srv_data.get("name")
                            if potential_name:
                                server_name = potential_name
                                break
                    except:
                        pass

            # Match Time
            raw_time = data.get("remainingMatchTime")
            if raw_time is not None:
                try:
                    seconds = int(raw_time)
                    m, s = divmod(seconds, 60)
                    h, m = divmod(m, 60)
                    match_time = f"{h}:{m:02}:{s:02}"
                except:
                    match_time = "0:00:00"
            else:
                 match_time = "0:00:00"

            return SessionInfo(
                server_name=server_name,
                map_name=map_name,
                player_count=int(player_count),
                team_allied_score=int(allied_score),
                team_axis_score=int(axis_score),
                allied_faction=int(allied_faction),
                axis_faction=int(axis_faction),
                match_time=str(match_time)
            )
            
        except Exception as e:
            logger.error(f"Error getting session info: {e}")
            return None

    def get_gamestate(self) -> dict:
        if not self.socket:
            try:
                self.connect()
            except:
                return {}

        try:
            req_body = {"Name": "gamestate", "Value": ""}
            self._send("GetServerInformation", req_body)
            response = self._read()
            
            if response.get("statusCode") != 200:
                return {}
                
            content_json = response.get("contentBody", "{}")
            data = json.loads(content_json) if isinstance(content_json, str) else content_json
            return data
            
        except Exception as e:
            logger.error(f"Error getting gamestate: {e}")
            return {}

# Alias for compatibility
RconClient = HLLRconClient
