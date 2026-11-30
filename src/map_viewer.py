import pygame
import os
import math
import statistics
import json
import logging
import time
import threading
import platform
import subprocess
from typing import List, Dict, Optional, Any, Set
from enum import Enum
from dataclasses import dataclass, field
from src.rcon_client import HLLRconClient, Player, ROLE_ID_KEY_MAP, SessionInfo, WorldPosition
from src.log_stream import LogStreamManager
from src.match_recorder import MatchRecorder
from src.match_replayer import MatchReplayer
from src.map_data import MAPS, UNKNOWN_MAP_NAME, Orientation, resolve_map_data
from src.session_manager import SessionManager

logger = logging.getLogger(__name__)

# Constants for Hell Let Loose
MAP_SIZE_METERS = 2000
UNREAL_TO_METERS = 100.0
WORLD_LIMIT = 100000.0 # 1km from center


class a:
    def __init__(self):
        ...

    def test(self):
        ...

class b:
    def __init__(self):
        ...

    def test(self):
        ...

a = a()
b = b()

a.test()
b.test()

class UnicodeFont:
    def __init__(self, font_names: List[str], size: int, bold: bool = False):
        self.fonts = []
        self._cache = {} # (text, antialias, color, background) -> Surface
        self._size_cache = {} # text -> (w, h)
        for name in font_names:
            try:
                f = pygame.font.SysFont(name, size, bold=bold)
                self.fonts.append(f)
            except Exception as e:
                logger.warning(f"Failed to load font {name}: {e}")
        
        if not self.fonts:
            self.fonts.append(pygame.font.SysFont("Arial", size, bold=bold))

    def render(self, text: str, antialias: bool, color: tuple, background=None) -> pygame.Surface:
        if not text:
            return pygame.Surface((1, 1), pygame.SRCALPHA)
        
        cache_key = (text, antialias, color, background)
        if cache_key in self._cache:
            return self._cache[cache_key]

        surfaces = []
        full_width = 0
        max_height = 0
        
        for char in text:
            selected_font = self.fonts[-1]
            for font in self.fonts:
                try:
                    m = font.metrics(char)
                    if m and m[0] is not None: 
                        selected_font = font
                        break
                except:
                    continue
            
            try:
                s = selected_font.render(char, antialias, color, background)
            except pygame.error:
                continue

            surfaces.append(s)
            full_width += s.get_width()
            max_height = max(max_height, s.get_height())
            
        if not surfaces:
            surf = pygame.Surface((1, 1), pygame.SRCALPHA)
        else:
            surf = pygame.Surface((full_width, max_height), pygame.SRCALPHA)
            if background:
                surf.fill(background)
            x_off = 0
            for s in surfaces:
                y_off = (max_height - s.get_height()) // 2
                surf.blit(s, (x_off, y_off))
                x_off += s.get_width()
        
        # Limit cache size to prevent memory leaks
        if len(self._cache) > 2000:
            self._cache.pop(next(iter(self._cache)))
        self._cache[cache_key] = surf
        return surf

    def size(self, text: str) -> tuple:
        if not text: return (0, 0)
        if text in self._size_cache:
            return self._size_cache[text]

        w = 0
        h = 0
        for char in text:
            selected_font = self.fonts[-1]
            for font in self.fonts:
                try:
                    m = font.metrics(char)
                    if m and m[0] is not None:
                        selected_font = font
                        break
                except: continue
            cw, ch = selected_font.size(char)
            w += cw
            h = max(h, ch)
        
        if len(self._size_cache) > 1000:
            self._size_cache.pop(next(iter(self._size_cache)))
        self._size_cache[text] = (w, h)
        return (w, h)

    def get_height(self):
        return self.fonts[0].get_height() if self.fonts else 10

class SpawnType(Enum):
    GARRISON = "garrison"
    OUTPOST = "outpost"
    UNKNOWN = "unknown"

@dataclass
class SpawnPoint:
    x: float
    y: float
    team: str
    spawn_type: SpawnType = SpawnType.UNKNOWN
    last_seen: float = field(default_factory=time.time)
    spawn_count: int = 1
    unit: str = ""
    used_by: Set[str] = field(default_factory=set)

class SpawnTracker:
    # 3000 units = 30m
    SPAWN_DISTANCE_DELTA = 3000 
    # 1000 units = 10m
    OUTPOST_DESTRUCTION_DISTANCE = 1000 
    # 500 units = 5m
    GARRISON_DESTRUCTION_DISTANCE = 500 
    
    SPAWN_TTL = {
        SpawnType.GARRISON: 300, # 5 min
        SpawnType.OUTPOST: 180, # 3 min
        SpawnType.UNKNOWN: 180
    }

    def __init__(self):
        self.spawns: List[SpawnPoint] = []
        self.lock = threading.Lock()

    def track_players(self, prev_players: Dict[str, Player], curr_players: List[Player]):
        with self.lock:
            for p in curr_players:
                # 1. Spawn Detection
                # prev_players uses string IDs
                prev_p = prev_players.get(str(p.id))
                if prev_p and not prev_p.position.is_spawned() and p.position.is_spawned():
                    self._handle_player_spawn(p)
                
                # 2. Destruction Detection (Enemy proximity)
                if p.position.is_spawned():
                    self._destroy_nearby_enemy_spawns(p)
            
            self._clean_expired_spawns()
            self._deduplicate_outposts()

    def _handle_player_spawn(self, player: Player):
        # Check proximity to existing spawns of same team
        found_idx = -1
        for i, s in enumerate(self.spawns):
            if s.team == player.team:
                dist = math.sqrt((s.x - player.position.x)**2 + (s.y - player.position.y)**2)
                if dist <= self.SPAWN_DISTANCE_DELTA:
                    found_idx = i
                    break
        
        if found_idx != -1:
            s = self.spawns[found_idx]
            s.last_seen = time.time()
            s.spawn_count += 1
            # Update average position (running average)
            s.x = (s.x * (s.spawn_count - 1) + player.position.x) / s.spawn_count
            s.y = (s.y * (s.spawn_count - 1) + player.position.y) / s.spawn_count
            if player.unit: s.used_by.add(player.unit)
        else:
            self.spawns.append(SpawnPoint(
                x=player.position.x,
                y=player.position.y,
                team=player.team,
                unit=player.unit or "",
                used_by={player.unit} if player.unit else set()
            ))
        
        self._analyze_spawn_types()

    def _destroy_nearby_enemy_spawns(self, player: Player):
        to_remove = []
        for i, s in enumerate(self.spawns):
            if s.team != player.team:
                dist = math.sqrt((s.x - player.position.x)**2 + (s.y - player.position.y)**2)
                if s.spawn_type == SpawnType.OUTPOST and dist <= self.OUTPOST_DESTRUCTION_DISTANCE:
                    to_remove.append(i)
                elif s.spawn_type == SpawnType.GARRISON and dist <= self.GARRISON_DESTRUCTION_DISTANCE:
                    to_remove.append(i)
                elif s.spawn_type == SpawnType.UNKNOWN and dist <= self.GARRISON_DESTRUCTION_DISTANCE:
                    to_remove.append(i)
        
        for i in sorted(to_remove, reverse=True):
            self.spawns.pop(i)

    def _deduplicate_outposts(self):
        """Ensure each squad only has one active Outpost (the most recently used one)."""
        # Group indices by (team, unit) for all OUTPOSTs
        # Only considers OUTPOSTs (used_by == 1 usually or explicit type)
        squad_ops = {} 
        
        for i, s in enumerate(self.spawns):
            # Only check Outposts that have a specific unit associated
            if s.spawn_type == SpawnType.OUTPOST and s.unit:
                key = (s.team, s.unit)
                if key not in squad_ops:
                    squad_ops[key] = []
                squad_ops[key].append(i)
        
        to_remove = []
        for key, indices in squad_ops.items():
            if len(indices) > 1:
                # Sort by last_seen descending (newest first)
                indices.sort(key=lambda idx: self.spawns[idx].last_seen, reverse=True)
                # Mark all but the first (newest) for removal
                to_remove.extend(indices[1:])
        
        # Remove duplicates
        if to_remove:
            # Sort reverse to avoid index shifting issues during pop
            for i in sorted(list(set(to_remove)), reverse=True):
                self.spawns.pop(i)

    def _analyze_spawn_types(self):
        for s in self.spawns:
            if len(s.used_by) > 1:
                s.spawn_type = SpawnType.GARRISON
            else:
                s.spawn_type = SpawnType.OUTPOST

    def _clean_expired_spawns(self):
        now = time.time()
        self.spawns = [s for s in self.spawns if now - s.last_seen < self.SPAWN_TTL.get(s.spawn_type, 300)]

    def get_spawns(self) -> List[SpawnPoint]:
        with self.lock:
            # Return deep copies to avoid threading issues
            return [SpawnPoint(
                x=s.x, y=s.y, team=s.team, spawn_type=s.spawn_type, 
                last_seen=s.last_seen, spawn_count=s.spawn_count, 
                unit=s.unit, used_by=set(s.used_by)
            ) for s in self.spawns]

class MapViewer:
    def __init__(self, rcon_client: Optional[HLLRconClient] = None):
        pygame.init()
        
        # Display settings
        self.screen_size = [1280, 720]
        self.screen = pygame.display.set_mode(self.screen_size, pygame.RESIZABLE)
        pygame.display.set_caption("Hell Let Loose Map Viewer")
        self.clock = pygame.time.Clock()
        
        # App State
        self.session_mgr = SessionManager()
        self.rcon = rcon_client
        self.app_state = "LIVE" if rcon_client else "AUTH"
        self.show_session_manager = False
        self.show_interface = True
        self.current_data_timestamp = time.time()
        
        # Performance/Animation timing
        self.last_update_time = time.time()
        self.last_frame_time = time.time()
        self.connection_status = "Connected" if rcon_client else "Disconnected"
        self.connection_error = None
        
        # Auth Screen UI State
        self.auth_inputs = {
            "name": "My Server",
            "host": "",
            "port": "27015",
            "password": "",
            "crcon_url": "",
            "crcon_token": ""
        }
        self.auth_cursors = {k: len(v) for k, v in self.auth_inputs.items()}
        self.auth_selections = {k: None for k in self.auth_inputs}
        self.auth_active_input = "host"
        self.save_session_checked = True
        self.auth_error = None
        self.auth_replay_btn_rect = pygame.Rect(0, 0, 0, 0)
        
        self.lock = threading.Lock()
        self.running = True
        self.players: List[Player] = []
        self.session_info: Optional[SessionInfo] = None
        self.current_map_name = ""
        
        
        # UNIVERSAL FONT STACK
        # We process these in order for EACH character.
        # 1. Tahoma/Verdana: Excellent readable text fonts (Cyrillic + Latin) on Windows.
        # 2. Segoe UI Emoji/Symbol: The best sources for symbols/stars/sparkles.
        # 3. Malgun Gothic: CJK Fallback.
        stack = [
            "PT Serif Expert",
            "Arial Unicode",
            "Tahoma",
            "Verdana",
            "Microsoft Sans Serif",
            "Segoe UI Emoji",
            "Segoe UI Symbol",
            "Malgun Gothic",
            "Arial"
        ]
        
        # Increased sizes for better readability with these fonts
        self.font = UnicodeFont(stack, 18)
        self.bold_font = UnicodeFont(stack, 24, bold=True)
        self.name_font = UnicodeFont(stack, 16)
        self.stats_font = UnicodeFont(stack, 18)
        self.stats_bold_font = UnicodeFont(stack, 24, bold=True)
        self.chat_font = UnicodeFont(stack, 21)
        self.chat_bold_font = UnicodeFont(stack, 21, bold=True)
        
        self.map_image: Optional[pygame.Surface] = None
        self._overlay_surface: Optional[pygame.Surface] = None
        self._grid_surface: Optional[pygame.Surface] = None
        self._last_screen_size = (0, 0)
        
        # Camera state
        self.zoom = 1.0
        self.pan_offset = [0, 0]
        self.is_dragging = False
        self.last_mouse_pos = (0, 0)
        
        self.team_colors = {
            "germany": (220, 30, 30),
            "dak": (220, 30, 30),
            "us": (30, 100, 220),
            "soviet": (30, 100, 220),
            "great britain": (30, 100, 220),
            "8th army": (30, 100, 220),
            "axis": (220, 30, 30),
            "allies": (30, 100, 220)
        }
        self.default_color = (30, 100, 220)
        
        self.role_icons: Dict[int, pygame.Surface] = {}
        self.team_icons: Dict[str, pygame.Surface] = {}
        self.rank_icons: Dict[int, pygame.Surface] = {}
        self.loadout_to_role = {
            "sturmtruppen": "assault", "nco": "officer", "point man": "rifleman",
            "ammo carrier": "support", "mechanic": "crewman", "standard issue": "rifleman",
            "veteran": "assault", "ambusher": "antitank", "sanitater": "medic",
            "pionier": "engineer", "technician": "crewman", "flammenwerfer": "support",
            "scout": "spotter", "grenadier": "assault", "raider": "assault", "gun crew": "antitank",
            "artillerysupport": "artillerysupport", "artilleryengineer": "artilleryengineer", "artilleryobserver": "artilleryobserver"
        }
        self._icon_cache = {} # (Surface, size) -> Surface
        self._load_assets()

        self.interpolation_data = {} # id -> {'player': Player, 'start_pos': (x,y), 'target_pos': (x,y), 'start_time': t, 'display_pos': (x,y)}
        self.last_update_time = time.time()
        self.team_cache = {} # name_lower -> team_name

        # Team side caching to prevent flickering
        self.cached_axis_is_start = None
        self.cached_map_for_sides = ""
        self.side_determination_history = []  # Track last N determinations
        self.SIDE_HISTORY_SIZE = 30  
        self._map_bg_cache = None # Scaled chunk
        self._map_bg_key = None # (source_rect, visible_rect_size)
        self._axis_is_start = None # Final determination
        
        self.spawn_tracker = SpawnTracker()
        self.detected_vehicles = [] # list of {'pos': (x,y), 'team': str, 'squad': str, 'players': [Player]}
        self.prev_players_map = {} # id -> Player (for spawn tracking)
        self.show_spawns = True
        self.show_vehicles = True

        self.active_bullets = [] # list of {'start_px': (x,y), 'end_px': (x,y), 'start_time': t, 'duration': 0.4}
        self.dying_players = {} # id -> {'pos_px': (x,y), 'death_time': t, 'color': (r,g,b), 'icon': Surface}
        self.dead_tombstones = {} # id -> time_of_death (to prevent reappearing for 5s)

        self._weapon_cache = {} # name -> Surface

        self.kill_feed = []
        self.kill_feed_lock = threading.Lock()
        
        self.chat_feed = []
        self.chat_lock = threading.Lock()
        # Chat log types to subscribe to
        self.chat_subscriptions = [
            "CHAT", "CAMERA", 
            "ADMIN PERMA BANNED", "ADMIN IDLE", 
            "ADMIN ANTI-CHEAT", "ADMIN BANNED", 
            "ADMIN MISC", "ADMIN"
        ]
        
        # Scoreboard state
        self.show_scoreboard = False
        self.selected_player_id = None
        self.scoreboard_scroll_offset = 0  # For scrolling stats
        self.scoreboard_player_rects = {}  # player_id -> pygame.Rect (for clickable rows)
        self.close_stats_rect = pygame.Rect(0, 0, 0, 0)
        
        # UI Rects (initialized to avoid AttributeError on first frame events)
        self.logout_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.sessions_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.stats_button_rect = pygame.Rect(0, 0, 0, 0)
        self.center_button_rect = pygame.Rect(0, 0, 0, 0)
        self.spawns_toggle_rect = pygame.Rect(0, 0, 0, 0)
        self.vehicles_toggle_rect = pygame.Rect(0, 0, 0, 0)
        self.search_button_rect = pygame.Rect(0, 0, 0, 0)
        self.replays_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.record_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.live_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.play_pause_rect = pygame.Rect(0, 0, 0, 0)
        self.rewind_rect = pygame.Rect(0, 0, 0, 0)
        self.forward_rect = pygame.Rect(0, 0, 0, 0)
        self.replay_bar_rect = pygame.Rect(0, 0, 0, 0)
        self.search_panel_rect = pygame.Rect(0, 0, 0, 0)
        self.search_input_rect = pygame.Rect(0, 0, 0, 0)
        self.save_check_rect = pygame.Rect(0, 0, 0, 0)
        self.auth_connect_rect = pygame.Rect(0, 0, 0, 0)
        self.auth_sessions_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.auth_folder_btn_rect = pygame.Rect(0, 0, 0, 0)
        
        self.session_close_rect = pygame.Rect(0, 0, 0, 0)
        self.session_import_btn = pygame.Rect(0, 0, 0, 0)
        self.session_item_rects = {}
        
        self.replay_menu_close_rect = pygame.Rect(0, 0, 0, 0)
        self.replay_folder_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.replay_play_buttons = {}
        
        # Import/Export Overlay State
        self.import_overlay_active = False
        self.import_input_text = ""
        self.import_input_cursor = 0
        self.import_selection_start = None # Index of selection start if any
        self.import_pass_text = ""
        self.import_pass_cursor = 0
        self.import_pass_selection = None

        self.export_overlay_active = False
        self.export_input_text = "24"
        self.export_session_id = None
        self.export_input_cursor = len(self.export_input_text)
        self.export_selection_start = None
        self.export_pass_text = ""
        self.export_pass_cursor = 0
        self.export_pass_selection = None
        
        self.active_overlay_field = "main" # "main" or "password"

        self.overlay_confirm_rect = pygame.Rect(0, 0, 0, 0)
        self.overlay_cancel_rect = pygame.Rect(0, 0, 0, 0)
        self.overlay_input_rect = pygame.Rect(0, 0, 0, 0)

        # Notification state
        self.ui_notification = None
        self.ui_notification_time = 0
        
        # Player search state
        self.show_player_search = False
        self.search_query = ""
        self.search_active = False  # Input field focused
        self.search_results = []  # Filtered list of players
        
        # Replay/UI state
        self.show_replay_menu = False
        self.is_scrubbing = False
        self.was_playing_before_scrub = False
        
        # Replay event tracking
        self.last_replay_index = -1
        self.last_replay_filename = ""
        self.processed_replay_events = set() # (type, killer, victim, time)

        # Initialize trackers if rcon is provided (legacy/autostart support)
        self.log_stream = None
        self.recorder = MatchRecorder()
        self.replayer = MatchReplayer()
        
        if self.rcon:
            self._start_connection(self.rcon)

    def _start_connection(self, rcon: HLLRconClient):
        """Initialize connection components for a given RCON client."""
        self.rcon = rcon
        self.log_stream = None
        if hasattr(rcon, 'crcon_ws_url') and rcon.crcon_ws_url:
            self.log_stream = LogStreamManager(rcon.crcon_ws_url, rcon.crcon_api_token)
            self.log_stream.subscribe("KILL", lambda d: self._on_kill(d, is_replay=False))
            for action in self.chat_subscriptions:
                self.log_stream.subscribe(action, lambda d: self._on_chat(d, is_replay=False))
            self.log_stream.start()
        
        self.connection_status = "Connected"
        self.connection_error = None
        self.auth_error = None
        
        # Reset feed/map state
        self.players = []
        self.kill_feed = []
        self.chat_feed = []
        self.interpolation_data = {}
        
        self.app_state = "LIVE"
        self.show_session_manager = False
        self.show_replay_menu = False

    def _open_recordings_folder(self):
        """Open the recordings directory in the system file explorer."""
        folder = os.path.abspath("recordings")
        if not os.path.exists(folder):
            os.makedirs(folder, exist_ok=True)
        
        try:
            if os.name == 'nt':
                os.startfile(folder)
            else:
                opener = 'open' if platform.system() == 'Darwin' else 'xdg-open'
                subprocess.call([opener, folder])
        except Exception as e:
            logger.error(f"Failed to open recordings folder: {e}")

    def _disconnect(self):
        """Shutdown connection and return to auth screen."""
        # 1. Immediate state change to stop drawing game elements
        self.app_state = "AUTH"
        self.connection_status = "Disconnected"
        
        # 2. Shutdown Log Stream
        if self.log_stream:
            ls = self.log_stream
            threading.Thread(target=ls.stop, daemon=True).start()
            self.log_stream = None
            
        # 3. Shutdown RCON
        if self.rcon:
            r = self.rcon
            # Null it first so polling thread sees it immediately
            self.rcon = None
            # Close socket if possible in background
            try:
                if hasattr(r, 'close'):
                    threading.Thread(target=r.close, daemon=True).start()
            except: pass

        # 4. Clear all game state to free memory and prevent UI ghosts
        with self.lock:
            self.players = []
            self.session_info = None
            self.interpolation_data = {}
            self.detected_vehicles = []
            self.dead_tombstones = {}
            self.chat_feed = []
            self.kill_feed = []
            self.selected_player_id = None
            self.current_map_name = ""
            self.map_image = None
            self._map_bg_cache = None
            self._grid_surface = None
            self._overlay_surface = None
        
        pygame.display.set_caption("HLL Geofences")
        self.connection_error = None

    def _on_kill(self, log_data, is_replay=False):
        # Isolation: Discard if event source doesn't match active mode
        if (self.app_state == "REPLAY" and not is_replay) or (self.app_state == "LIVE" and is_replay):
            return

        if is_replay:
            killer = log_data.get('player') or log_data.get('player_name_1') or 'Unknown'
            victim = log_data.get('player2') or log_data.get('player_name_2') or 'Unknown'
            logger.info(f"[REPLAY EVENT] Kill triggered: {killer} -> {victim} | Msg: {log_data.get('message')}")

        with self.kill_feed_lock:
            # Add to feed with entry time
            log_data['entry_time'] = time.time() if self.app_state == "LIVE" else self.current_data_timestamp
            self.kill_feed.insert(0, log_data)
            # Keep only last 10
            if len(self.kill_feed) > 10:
                self.kill_feed = self.kill_feed[:10]
        
        # Animations logic
        k_id = log_data.get('player_id_1')
        v_id = log_data.get('player_id_2')
        k_name = log_data.get('player_name_1')
        v_name = log_data.get('player_name_2')

        now = self.current_data_timestamp
        with self.lock:
            # Robust lookup helper that returns (key, data)
            def find_data(p_id, p_name):
                # 1. Try ID
                if p_id:
                    d = self.interpolation_data.get(p_id)
                    if d: return (p_id, d)
                
                # 2. Try Name (Robust)
                if p_name:
                    target = p_name.strip().lower()
                    for key, d in self.interpolation_data.items():
                        if d['player'].name.strip().lower() == target:
                            return (key, d)
                return (None, None)

            k_key, killer_data = find_data(k_id, k_name)
            v_key, victim_data = find_data(v_id, v_name)

            # ALWAYS mark as dead if we know who it is, to prevent "Rifleman" glitches
            # Store NORMALIZED keys (stripped, lower) for name matching
            if v_id: self.dead_tombstones[str(v_id)] = now
            if v_name: self.dead_tombstones[v_name.strip().lower()] = now
            
            if victim_data:
                # IMPORTANT: Mark the ACTUAL KEY used in interpolation_data
                # This guarantees the Main Loop will skip it
                if v_key: self.dead_tombstones[v_key] = now
                self.dead_tombstones[str(v_key)] = now # just in case of type diff
                
                # Also mark the Name found in data
                p = victim_data['player']
                self.dead_tombstones[p.name.strip().lower()] = now

            # Deduplicate: Remove ANY existing death for this player (Name or ID)
            # This prevents "Double Icon" where one entry uses ID and another uses Name
            keys_to_remove = []
            v_name_norm = v_name.strip().lower() if v_name else ""
            v_id_str = str(v_id) if v_id else ""
            
            for key, entry in self.dying_players.items():
                entry_name = entry.get('name', '').strip().lower()
                # Check for ID match (if key is ID) or Name match
                if key == v_id_str or key == v_name_norm:
                    keys_to_remove.append(key)
                elif entry_name and entry_name == v_name_norm:
                    keys_to_remove.append(key)
            
            for k in keys_to_remove:
                del self.dying_players[k]

            if killer_data and victim_data:
                # Add tracer bullet
                self.active_bullets.append({
                    'start_world': killer_data['display_pos'],
                    'end_world': victim_data['display_pos'],
                    'start_time': now,
                    'duration': 0.6 
                })
                
                # Mark for death effect
                p = victim_data['player']
                # Prefer ID as key, fall back to Name
                d_key = str(v_id) if v_id else v_name.strip().lower()
                
                self.dying_players[d_key] = {
                    'world_pos': victim_data['display_pos'],
                    'death_time': now,
                    'duration': 1.5,
                    'color': self.team_colors.get(p.team.lower(), self.default_color),
                    'role_id': p.role_id,
                    'role': p.role,
                    'loadout': p.loadout, # Store loadout for fallback resolution
                    'name': p.name
                }

    def _on_chat(self, log_data, is_replay=False):
        # Isolation: Discard if event source doesn't match active mode
        if (self.app_state == "REPLAY" and not is_replay) or (self.app_state == "LIVE" and is_replay):
            return

        import re
        # Enhance chat data by parsing the message if possible
        message = log_data.get('message', '')
        
        # 1. Immediate Clean: Strip parenthetical IDs from message end (SteamID, EGS, etc)
        # We look for something like " (abc123...)" at the very end of the string
        message = re.sub(r'\s+[\(\[][a-zA-Z0-9]{10,}[\)\]]$', '', message.strip()).strip()
        log_data['message'] = message
        
        # Defaults
        log_data['squad'] = None
        log_data['is_unit_chat'] = False

        # 2. Heuristic parsing for common HLL chat formats
        # Format A: CHAT[Team][Unit] Name: Message
        # Format B: CHAT[Team] Name: Message
        # Format C: Name: Message
        
        match_full = re.search(r'CHAT\[(.*?)\].*?\[(.*?)\].*?([^:]+):\s+(.*)', message)
        match_simple = re.search(r'CHAT\[(.*?)\].*?([^:]+):\s+(.*)', message)
        
        if match_full:
            log_data['player'] = match_full.group(3).strip()
            msg_text = match_full.group(4).strip()
            log_data['message'] = re.sub(r'\s+[\(\[][a-zA-Z0-9]{10,}[\)\]]$', '', msg_text).strip()
            log_data['squad'] = match_full.group(2).strip()
            log_data['is_unit_chat'] = True
        elif match_simple:
            log_data['player'] = match_simple.group(2).strip()
            msg_text = match_simple.group(3).strip()
            log_data['message'] = re.sub(r'\s+[\(\[][a-zA-Z0-9]{10,}[\)\]]$', '', msg_text).strip()
        elif ":" in message and (not log_data.get('player') or log_data['player'] in ['Unknown', 'None']):
            parts = message.split(':', 1)
            log_data['player'] = parts[0].strip()
            msg_text = parts[1].strip()
            log_data['message'] = re.sub(r'\s+[\(\[][a-zA-Z0-9]{10,}[\)\]]$', '', msg_text).strip()

        # 3. Robust Identity Resolution from interpolation_data (Live Data)
        p_name = log_data.get('player', 'Unknown')
        p_info = None
        
        def normalize(n): return n.strip().lower()

        with self.lock:
            players_list = [d['player'] for d in self.interpolation_data.values()]
            
        if p_name and p_name not in ['Unknown', 'None']:
            target = normalize(p_name)
            p_info = next((p for p in players_list if normalize(p.name) == target), None)
            if not p_info:
                p_info = next((p for p in players_list if target in normalize(p.name) or normalize(p.name) in target), None)

        # 4. If still Unknown, try sniffing message content for player names
        if not p_info or p_name in ['Unknown', 'None']:
            full_msg = log_data.get('message', '')
            sorted_players = sorted(players_list, key=lambda p: len(p.name), reverse=True)
            for p in sorted_players:
                if full_msg.startswith(p.name + ":"):
                    p_info = p
                    log_data['player'] = p.name
                    log_data['message'] = full_msg[len(p.name)+1:].strip()
                    break

        # 5. Apply resolved identity (Squad, Team, Color)
        if p_info:
            log_data['squad'] = p_info.unit if p_info.unit and p_info.unit != "None" else "No Unit"
            t = p_info.team.lower()
            if any(x in t for x in ['germany', 'axis', 'dak']):
                log_data['color'] = (255, 70, 70) 
            elif any(x in t for x in ['us', 'allies', 'soviet', 'britain', 'commonwealth', 'uk']):
                log_data['color'] = (70, 130, 255) 
            else:
                 log_data['color'] = (200, 200, 200)
        else:
            # Fallback: Try parsing message content for team identifiers
            msg_lower = message.lower()
            # Check for team indicators in various formats
            if any(x in msg_lower for x in ['[axis]', '[germany]', 'chat[axis]', 'chat[germany]', '(axis)', '(germany)']):
                log_data['color'] = (255, 70, 70)
            elif any(x in msg_lower for x in ['[allies]', '[us]', '[soviet]', '[britain]', 'chat[allies]', 'chat[us]', '(allies)', '(us)']):
                log_data['color'] = (70, 130, 255)
            else:
                # Last resort: use team cache or default
                log_data['color'] = self._resolve_team_color(p_name, message)

        with self.chat_lock:
            log_data['entry_time'] = time.time() if self.app_state == "LIVE" else self.current_data_timestamp
            self.chat_feed.insert(0, log_data)
            if len(self.chat_feed) > 20: self.chat_feed = self.chat_feed[:20]

    def _find_weapon_image(self, weapon_name: str) -> Optional[pygame.Surface]:
        if not weapon_name: return None
        
        if weapon_name in self._weapon_cache:
            return self._weapon_cache[weapon_name]
            
        # sanitize
        clean_name = weapon_name.replace("/", "")
        
        img = None
        # Try exact match first
        path = os.path.join("assets", "weapons", clean_name + ".png")
        if os.path.exists(path):
            try:
                img = pygame.image.load(path).convert_alpha()
            except: pass
            
        if not img:
            # Try case-insensitive
            weapons_dir = os.path.join("assets", "weapons")
            if os.path.exists(weapons_dir):
                for f in os.listdir(weapons_dir):
                    if f.lower() == (clean_name + ".png").lower():
                        try:
                            img = pygame.image.load(os.path.join(weapons_dir, f)).convert_alpha()
                            break
                        except: pass
        
        self._weapon_cache[weapon_name] = img
        return img

    def _resolve_team_color(self, player_name: str, message_context: str = "") -> tuple:
        import re
        default = (200, 200, 200)
        if not player_name or player_name == 'Unknown':
            return default
            
        # Normalize target name (strip tags if possible or just lower)
        # 1. Strip parenthetical IDs from name if present: "Name (123...)"
        clean_name = re.sub(r'\s+[\(\[][a-zA-Z0-9]{10,}[\)\]]$', '', player_name.strip()).strip()
        target = clean_name.lower()
        
        # 2. Try active player list (robust name match)
        with self.lock:
            for p in self.players:
                p_name_lower = p.name.lower()
                # Exact match
                if p.name == clean_name:
                    return self.team_colors.get(p.team.lower(), default)
                # Match when log has [TAG] but list doesn't? OR vice versa?
                # Using 'in' and 'endswith' for maximum robustness
                if target == p_name_lower or target.endswith(" " + p_name_lower) or target.endswith("]" + p_name_lower):
                    return self.team_colors.get(p.team.lower(), default)
                if p_name_lower in target or target in p_name_lower:
                    return self.team_colors.get(p.team.lower(), default)
        
        # 3. Try team cache (persists across frames)
        if target in self.team_cache:
            return self.team_colors.get(self.team_cache[target].lower(), default)
        
        # 4. Fallback to message text parsing
        if message_context:
            low_msg = message_context.lower()
            if '(axis)' in low_msg: return (220, 30, 30)
            if '(allies)' in low_msg: return (30, 100, 220)
            
        return default

    def _draw_kill_feed(self):
        now = self.current_data_timestamp
        with self.kill_feed_lock:
            # Filter out old kills (> 10s)
            self.kill_feed = [k for k in self.kill_feed if now - k['entry_time'] < 10.0]
            
            # Layout constants
            ENTRY_HEIGHT = 30
            PADDING = 5
            MARGIN_RIGHT = 20
            MARGIN_TOP = 60
            
            y_offset = MARGIN_TOP
            
            for kill in self.kill_feed:
                age = now - kill['entry_time']
                alpha = 255
                if age > 8.5: # Fade out last 1.5s (before 10s filter)
                    alpha = int(255 * (1.0 - (age - 8.5) / 1.5))
                
                msg = kill.get('message', '')
                killer_name = kill.get('player') or kill.get('player_name_1') or 'Unknown'
                victim_name = kill.get('player2') or kill.get('player_name_2') or 'Unknown'
                weapon = kill.get('weapon', 'Unknown')

                # Determine colors
                k_context = ""
                v_context = ""
                if '->' in msg:
                    parts = msg.split('->')
                    k_context = parts[0]
                    v_context = parts[1] if len(parts) > 1 else ""

                killer_color = self._resolve_team_color(killer_name, k_context)
                victim_color = self._resolve_team_color(victim_name, v_context)

                # Load weapon image
                weapon_image = self._find_weapon_image(weapon)

                if weapon_image:
                    # Optimize scale
                    target_h = 24 
                    orig_w, orig_h = weapon_image.get_size()
                    scale = target_h / orig_h
                    new_w = int(orig_w * scale)
                    weapon_image = pygame.transform.scale(weapon_image, (new_w, target_h))
                    
                    # Flip horizontally (Requested to KEEP this behavior)
                    weapon_image = pygame.transform.flip(weapon_image, True, False)

                # Render text
                k_surf = self.bold_font.render(killer_name, True, killer_color)
                v_surf = self.bold_font.render(victim_name, True, victim_color)
                
                # Weapon fallback text
                w_surf = None
                if not weapon_image:
                    w_surf = self.bold_font.render(f"[{weapon}]", True, (150, 150, 150))

                # Apply alpha
                k_surf.set_alpha(alpha)
                v_surf.set_alpha(alpha)
                if weapon_image: weapon_image.set_alpha(alpha)
                if w_surf: w_surf.set_alpha(alpha)

                # Calculate dimensions
                mid_width = weapon_image.get_width() if weapon_image else w_surf.get_width()
                mid_width += (PADDING * 2) 
                
                total_width = k_surf.get_width() + mid_width + v_surf.get_width() + (PADDING * 2)
                
                # Background box
                bg_w = total_width + 10
                bg_h = ENTRY_HEIGHT
                x_pos = self.screen_size[0] - MARGIN_RIGHT - bg_w
                
                # Draw background using pre-created or direct drawing
                # Direct drawing with alpha is often faster than Surface allocation
                if not hasattr(self, '_kill_bg_surf'):
                    self._kill_bg_surf = pygame.Surface((1000, ENTRY_HEIGHT), pygame.SRCALPHA)
                
                # We can reuse a single surface for all kill bgs by just slicing it
                # or drawing directly. Pygame 2.0+ draw.rect supports alpha if surface has SRCALPHA
                # But self.screen usually doesn't have SRCALPHA.
                # Let's use a small reusable surface.
                self._kill_bg_surf.fill((0, 0, 0, 0))
                pygame.draw.rect(self._kill_bg_surf, (0, 0, 0, int(160 * (alpha/255))), (0, 0, bg_w, bg_h), border_radius=6)
                self.screen.blit(self._kill_bg_surf, (x_pos, y_offset), (0, 0, bg_w, bg_h))

                # Draw contents
                curr_x = x_pos + 5 + PADDING 
                
                # Killer
                text_y = y_offset + (ENTRY_HEIGHT - k_surf.get_height()) // 2
                self.screen.blit(k_surf, (curr_x, text_y))
                curr_x += k_surf.get_width() + PADDING
                
                # Weapon
                if weapon_image:
                    icon_y = y_offset + (ENTRY_HEIGHT - weapon_image.get_height()) // 2
                    self.screen.blit(weapon_image, (curr_x, icon_y))
                    curr_x += weapon_image.get_width() + PADDING
                else:
                    self.screen.blit(w_surf, (curr_x, text_y))
                    curr_x += w_surf.get_width() + PADDING
                
                # Victim
                self.screen.blit(v_surf, (curr_x, text_y))

                y_offset += (ENTRY_HEIGHT + 2) 


    def _draw_chat(self):
        now = self.current_data_timestamp
        with self.chat_lock:
            # Filter out old messages (> 20s)
            self.chat_feed = [c for c in self.chat_feed if now - c['entry_time'] < 20.0]
            
            # Layout constants
            MARGIN_LEFT = 20
            MARGIN_TOP = 60
            MAX_CHAT_WIDTH = int(self.screen_size[0] * 0.45) # Limit to 45% screen width
            
            y_offset = MARGIN_TOP
            
            for msg in self.chat_feed:
                age = now - msg['entry_time']
                alpha = 255
                if age > 17.0: # Fade out last 3s
                    alpha = max(0, min(255, int(255 * (1.0 - (age - 17.0) / 3.0))))
                
                action = msg.get('action', 'CHAT')
                message = msg.get('message', '')
                player_name = msg.get('player') or 'Unknown'
                squad_name = msg.get('squad') or 'No Unit'
                if squad_name == "None": squad_name = "No Unit"
                
                # Resolving Colors
                base_color = msg.get('color', (200, 200, 200))
                if "ADMIN" in action:
                    base_color = (255, 215, 0) # Gold
                elif "CAMERA" in action:
                    base_color = (0, 250, 250) # Cyan
                
                time_str = time.strftime("[%H:%M]", time.localtime(msg['entry_time']))
                
                rows_surfs = [] # List of rows, each row is a list of (surface, x_offset)
                
                if "ADMIN" in action or "CAMERA" in action:
                    # Special wrap logic for long admin/camera logs
                    full_text = f"{time_str} {message}"
                    if "ADMIN" in action and player_name != "Unknown":
                        full_text = f"{time_str} {player_name}: {message}"
                    
                    words = full_text.split(' ')
                    curr_line_text = ""
                    for w in words:
                        test = curr_line_text + (" " if curr_line_text else "") + w
                        if self.chat_font.size(test)[0] < MAX_CHAT_WIDTH - 10:
                            curr_line_text = test
                        else:
                            s = self.chat_font.render(curr_line_text, True, base_color)
                            rows_surfs.append([(s, 0)])
                            curr_line_text = w
                    if curr_line_text:
                        s = self.chat_font.render(curr_line_text, True, base_color)
                        rows_surfs.append([(s, 0)])
                
                else:
                    # PLAYER CHAT with bold squad/name and team-colored message
                    prefix_chunks = [
                        (f"{time_str} ", self.chat_font, (170, 170, 180)),
                        (f"{squad_name} ", self.chat_bold_font, base_color),
                    ]
                    if msg.get('is_unit_chat', False):
                        prefix_chunks.append(("(Unit) ", self.chat_font, base_color))
                    prefix_chunks.append((f"{player_name}: ", self.chat_font, (230, 230, 230)))
                    
                    # Compute prefix width
                    curr_row = []
                    curr_x = 0
                    for txt, fnt, clr in prefix_chunks:
                        s = fnt.render(txt, True, clr)
                        curr_row.append((s, curr_x))
                        curr_x += s.get_width()
                    
                    # Wrap message words
                    words = message.split(' ')
                    for w in words:
                        w_surf = self.chat_font.render(w + " ", True, base_color)
                        if curr_x + w_surf.get_width() < MAX_CHAT_WIDTH - 10:
                            curr_row.append((w_surf, curr_x))
                            curr_x += w_surf.get_width()
                        else:
                            # Push current row and start newline
                            rows_surfs.append(curr_row)
                            curr_row = [(w_surf, 0)]
                            curr_x = w_surf.get_width()
                    if curr_row:
                        rows_surfs.append(curr_row)

                # Rendering rows
                for row in rows_surfs:
                    if not row: continue
                    l_width = max(s[0].get_width() + s[1] for s in row)
                    l_height = max(s[0].get_height() for s in row)
                    line_h = max(24, l_height + 4)
                    
                    # Background shadow
                    if not hasattr(self, '_chat_bg_surf'):
                        self._chat_bg_surf = pygame.Surface((int(self.screen_size[0] * 0.5), 60), pygame.SRCALPHA)
                    
                    self._chat_bg_surf.fill((0, 0, 0, 0))
                    pygame.draw.rect(self._chat_bg_surf, (0, 0, 0, int(140*(alpha/255))), (0, 0, l_width + 12, line_h), border_radius=4)
                    self.screen.blit(self._chat_bg_surf, (MARGIN_LEFT, y_offset), (0, 0, l_width + 12, line_h))
                    
                    for s, x in row:
                        s.set_alpha(alpha)
                        self.screen.blit(s, (MARGIN_LEFT + 6 + x, y_offset + (line_h - s.get_height()) // 2))
                    
                    y_offset += line_h + 2
                    if y_offset > self.screen_size[1] - 150:
                        break
                
                y_offset += 4 # Small gap between messages
                
    def _get_scaled_icon(self, surf, size):
        key = (surf, size)
        if key in self._icon_cache: return self._icon_cache[key]
        scaled = pygame.transform.scale(surf, (size, size))
        self._icon_cache[key] = scaled
        return scaled

    def _draw_scoreboard(self, players_override=None):
        """Draw scoreboard overlay with teams, squads, and player statistics."""
        players_to_use = players_override if players_override is not None else self.players
        
        # Clear scoreboard player rects for this frame
        self.scoreboard_player_rects = {}
        
        # Semi-transparent background with blur effect
        overlay = pygame.Surface(self.screen_size, pygame.SRCALPHA)
        overlay.fill((10, 10, 15, 220))
        self.screen.blit(overlay, (0, 0))
        
        # Group players by team and squad
        teams = {}
        for player in players_to_use:
            team = player.team
            squad = player.unit if player.unit and player.unit != "None" else "No Squad"
            
            if team not in teams:
                teams[team] = {}
            if squad not in teams[team]:
                teams[team][squad] = []
            teams[team][squad].append(player)
        
        # Separate into Axis and Allied
        axis_teams = {}
        allied_teams = {}
        
        for team, squads in teams.items():
            team_lower = team.lower()
            if 'germany' in team_lower or 'dak' in team_lower or 'axis' in team_lower:
                axis_teams[team] = squads
            else:
                allied_teams[team] = squads
        
        # Reduced gap layout
        SB_START_Y = 100
        SB_LINE_HEIGHT = 28
        SB_HEADER_HEIGHT = 34
        SB_INNER_PADDING = 12
        SB_COLUMN_WIDTH = min(680, (self.screen_size[0] - 60) // 2)
        SB_HEADER_ROW_H = 24
        SB_TEAM_TOTAL_H = 30
        SB_COL_GAP = 52 # Narrower columns for stats to give names room
        
        # Helper function to calculate squad stats
        def calc_squad_stats(players):
            total_kills = sum(p.kills for p in players)
            total_deaths = sum(p.deaths for p in players)
            total_combat = sum(p.combat_score for p in players)
            total_offense = sum(p.offense_score for p in players)
            total_defense = sum(p.defense_score for p in players)
            total_support = sum(p.support_score for p in players)
            
            kd_ratio = total_kills / total_deaths if total_deaths > 0 else total_kills
            return {
                'kills': total_kills,
                'deaths': total_deaths,
                'kd': kd_ratio,
                'combat': total_combat,
                'offense': total_offense,
                'defense': total_defense,
                'support': total_support,
                'size': len(players)
            }
        
        # Helper to draw rounded rect
        def draw_rounded_rect(surface, color, rect, radius=8):
            pygame.draw.rect(surface, color, rect, border_radius=radius)
        
        # 1. Calculate row heights (scrollable part only)
        def calc_rows_height(team_data_dict):
            h = 4 + SB_TEAM_TOTAL_H + 6 # Team Total row + margins
            for squad_players in team_data_dict.values():
                h += SB_HEADER_HEIGHT + 2 # Squad header
                h += len(squad_players) * SB_LINE_HEIGHT # Player rows
                h += 8 # Gap after squad (including divider)
            return h

        # Flatten squads
        axis_squads = {}
        for team_name, squads in axis_teams.items():
            for squad_name, players in squads.items():
                if squad_name not in axis_squads: axis_squads[squad_name] = []
                axis_squads[squad_name].extend(players)
        
        allied_squads = {}
        for team_name, squads in allied_teams.items():
            for squad_name, players in squads.items():
                if squad_name not in allied_squads: allied_squads[squad_name] = []
                allied_squads[squad_name].extend(players)

        # Header height (Sticky block)
        TEAM_H = 38
        STATS_HEAD_H = SB_HEADER_ROW_H
        STICKY_H = TEAM_H + 6 + STATS_HEAD_H

        axis_rows_h = calc_rows_height(axis_squads)
        allied_rows_h = calc_rows_height(allied_squads)
        max_rows_h = max(axis_rows_h, allied_rows_h)

        # Max scroll is rows overflow below the sticky block
        available_h = self.screen_size[1] - (SB_START_Y + STICKY_H)
        self.scoreboard_max_scroll = max(0, max_rows_h - available_h + 200)
        
        # Clamp once per frame
        self.scoreboard_scroll_offset = max(0, min(self.scoreboard_max_scroll, self.scoreboard_scroll_offset))

        # Centering logic
        COL_GAP = 20
        TOTAL_W = SB_COLUMN_WIDTH * 2 + COL_GAP
        MARGIN_X = (self.screen_size[0] - TOTAL_W) // 2

        # PRE-CREATE REUSABLE SURFACES FOR SCOREBOARD (Avoid frame allocations)
        if not hasattr(self, '_sb_stripe_surf'):
            self._sb_stripe_surf = pygame.Surface((SB_COL_GAP, 2000), pygame.SRCALPHA)
            self._sb_stripe_surf.fill((255, 255, 255, 45))
            self._sb_total_bg = pygame.Surface((SB_COLUMN_WIDTH, SB_TEAM_TOTAL_H), pygame.SRCALPHA)
            draw_rounded_rect(self._sb_total_bg, (70, 70, 100, 220), self._sb_total_bg.get_rect(), 8)
            self._sb_sq_bg = pygame.Surface((SB_COLUMN_WIDTH, SB_HEADER_HEIGHT), pygame.SRCALPHA)
            draw_rounded_rect(self._sb_sq_bg, (60, 60, 85, 200), self._sb_sq_bg.get_rect(), 8)
            self._sb_row_bg = pygame.Surface((SB_COLUMN_WIDTH - 10, SB_LINE_HEIGHT), pygame.SRCALPHA)
            self._sb_row_bg.fill((40, 40, 60, 100))
            self._sb_sticky_bg_axis = pygame.Surface((SB_COLUMN_WIDTH, TEAM_H), pygame.SRCALPHA)
            self._sb_sticky_bg_allied = pygame.Surface((SB_COLUMN_WIDTH, TEAM_H), pygame.SRCALPHA)
            self._sb_stats_labels_bg = pygame.Surface((SB_COLUMN_WIDTH, SB_HEADER_ROW_H), pygame.SRCALPHA)
            self._sb_stats_labels_bg.fill((30, 30, 45, 255))

        # Draw Columns Wrapper
        def draw_column_content(team_data, x_start, base_color):
            # Clip to area below sticky header
            old_clip = self.screen.get_clip()
            clip_y = SB_START_Y + STICKY_H
            self.screen.set_clip(pygame.Rect(x_start, clip_y, SB_COLUMN_WIDTH, self.screen_size[1] - clip_y))

            y = clip_y - self.scoreboard_scroll_offset
            
            # --- Column Striping Background ---
            headers = ["Combat", "Offense", "Defense", "Support", "Kills", "Deaths"]
            start_stats_x = x_start + SB_COLUMN_WIDTH - (len(headers) * SB_COL_GAP) - SB_INNER_PADDING
            
            stripe_surf = self._sb_stripe_surf
            for i in range(len(headers)):
                if i % 2 == 1:
                    self.screen.blit(stripe_surf, (start_stats_x + i * SB_COL_GAP, y))
                # Draw subtle vertical divider lines
                pygame.draw.line(self.screen, (120, 120, 140, 60), 
                                 (start_stats_x + i * SB_COL_GAP, clip_y), 
                                 (start_stats_x + i * SB_COL_GAP, self.screen_size[1]), 1)

            # 3. Team Total
            pygame.draw.line(self.screen, (100, 100, 110), (x_start + SB_INNER_PADDING, y), (x_start + SB_COLUMN_WIDTH - SB_INNER_PADDING, y), 2)
            y += 4
            self.screen.blit(self._sb_total_bg, (x_start, y))
            
            label = f"TOTAL ({calc_squad_stats([p for ps in team_data.values() for p in ps])['size']})"
            max_label_w = start_stats_x - (x_start + SB_INNER_PADDING) - 10
            ls = self.stats_bold_font.render(label, True, (255, 255, 140))
            if ls.get_width() > max_label_w:
                ls = self.stats_bold_font.render(f"T ({label.split('(')[1]}", True, (255, 255, 140))
            self.screen.blit(ls, (x_start + SB_INNER_PADDING, y + (SB_TEAM_TOTAL_H - ls.get_height()) // 2))
            
            t_s = calc_squad_stats([p for ps in team_data.values() for p in ps])
            vals = [t_s['combat'], t_s['offense'], t_s['defense'], t_s['support'], t_s['kills'], t_s['deaths']]
            for i, v in enumerate(vals):
                vs = self.stats_bold_font.render(str(v), True, (255, 255, 140))
                self.screen.blit(vs, (start_stats_x + i * SB_COL_GAP + (SB_COL_GAP - vs.get_width())//2, y + (SB_TEAM_TOTAL_H - vs.get_height()) // 2))
            y += SB_TEAM_TOTAL_H + 6

            # 4. Squads
            s_names = sorted(team_data.keys(), key=lambda s: (1 if s == "No Squad" else 0, s))
            for s_name in s_names:
                players = team_data[s_name]
                sq_stats = calc_squad_stats(players)
                self.screen.blit(self._sb_sq_bg, (x_start, y))
                
                st = f"{s_name} ({sq_stats['size']})"
                ss = self.stats_bold_font.render(st, True, (255, 230, 140))
                if ss.get_width() > max_label_w:
                    ss = self.stats_bold_font.render(f"{s_name[:4]}.. ({sq_stats['size']})", True, (255, 230, 140))
                self.screen.blit(ss, (x_start + SB_INNER_PADDING, y + (SB_HEADER_HEIGHT - ss.get_height()) // 2))
                
                sq_vals = [sq_stats['combat'], sq_stats['offense'], sq_stats['defense'], sq_stats['support'], sq_stats['kills'], sq_stats['deaths']]
                for i, v in enumerate(sq_vals):
                    vs = self.stats_bold_font.render(str(v), True, (230, 230, 230))
                    self.screen.blit(vs, (start_stats_x + i * SB_COL_GAP + (SB_COL_GAP - vs.get_width())//2, y + (SB_HEADER_HEIGHT - vs.get_height()) // 2))
                y += SB_HEADER_HEIGHT + 2
                
                s_p = sorted(players, key=lambda p: p.combat_score, reverse=True)
                for idx, p in enumerate(s_p):
                    # Create clickable rect for this player row
                    row_rect = pygame.Rect(x_start + 5, y, SB_COLUMN_WIDTH - 10, SB_LINE_HEIGHT)
                    self.scoreboard_player_rects[p.id] = row_rect
                    
                    # Check hover state
                    mouse_pos = pygame.mouse.get_pos()
                    is_hover = row_rect.collidepoint(mouse_pos) if mouse_pos else False
                    
                    # Draw row background with hover effect
                    if is_hover:
                        # Brighter background on hover
                        hover_surf = pygame.Surface((SB_COLUMN_WIDTH - 10, SB_LINE_HEIGHT), pygame.SRCALPHA)
                        hover_surf.fill((70, 70, 100, 120))
                        self.screen.blit(hover_surf, (x_start + 5, y))
                    elif idx % 2 == 0:
                        self.screen.blit(self._sb_row_bg, (x_start + 5, y))
                    
                    cx = x_start + SB_INNER_PADDING
                    rk = ROLE_ID_KEY_MAP.get(p.role_id)
                    if rk and rk in self.role_icons:
                        isiz = 18
                        iscl = self._get_scaled_icon(self.role_icons[rk], isiz)
                        self.screen.blit(iscl, (cx, y + (SB_LINE_HEIGHT - isiz) // 2))
                        cx += isiz + 8
                    
                    lvl_text = str(getattr(p, 'level', 0))
                    lvl_surf = self.name_font.render(lvl_text, True, (160, 160, 175))
                    self.screen.blit(lvl_surf, (cx, y + (SB_LINE_HEIGHT - lvl_surf.get_height()) // 2))
                    cx += 30
                    
                    p_text = p.name
                    max_name_w = start_stats_x - cx - 5
                    p_surf = self.stats_font.render(p_text, True, (255, 255, 255))
                    if p_surf.get_width() > max_name_w:
                        while len(p_text) > 3 and self.stats_font.render(p_text + "..", True, (255, 255, 255)).get_width() > max_name_w:
                            p_text = p_text[:-1]
                        p_text += ".."
                    cl = (255, 255, 210) if p.role in ["officer", "tankcommander", "spotter"] else (240, 240, 245)
                    ns = self.stats_font.render(p_text, True, cl)
                    self.screen.blit(ns, (cx, y + (SB_LINE_HEIGHT - ns.get_height()) // 2))
                    
                    p_s = [p.combat_score, p.offense_score, p.defense_score, p.support_score, p.kills, p.deaths]
                    for i, v in enumerate(p_s):
                        vs = self.stats_font.render(str(v), True, (210, 210, 215))
                        self.screen.blit(vs, (start_stats_x + i * SB_COL_GAP + (SB_COL_GAP - vs.get_width())//2, y + (SB_LINE_HEIGHT - vs.get_height()) // 2))
                    y += SB_LINE_HEIGHT
                
                pygame.draw.line(self.screen, (100, 100, 115), (x_start + SB_INNER_PADDING, y + 2), (x_start + SB_COLUMN_WIDTH - SB_INNER_PADDING, y + 2), 1)
                y += 8
            self.screen.set_clip(old_clip)

        def draw_sticky_header(x_start, title, base_color, team_name=None):
            # 1. Team Header Block
            h_bg = self._sb_sticky_bg_axis if "AXIS" in title else self._sb_sticky_bg_allied
            draw_rounded_rect(h_bg, (*base_color, 240), h_bg.get_rect(), 6)
            self.screen.blit(h_bg, (x_start, SB_START_Y))
            
            # Icon
            tx = x_start + SB_INNER_PADDING
            if team_name and team_name in self.team_icons:
                isiz = 24
                iscl = self._get_scaled_icon(self.team_icons[team_name], isiz)
                self.screen.blit(iscl, (tx, SB_START_Y + (TEAM_H - isiz) // 2))
                tx += isiz + 10

            t_surf = self.bold_font.render(title, True, (255, 255, 255))
            self.screen.blit(t_surf, (tx, SB_START_Y + (TEAM_H - t_surf.get_height()) // 2))
            
            # 2. Stats Labels Block
            self.screen.blit(self._sb_stats_labels_bg, (x_start, SB_START_Y + TEAM_H + 6))
            
            headers = ["Combat", "Offense", "Defense", "Support", "Kills", "Deaths"]
            start_stats_x = x_start + SB_COLUMN_WIDTH - (len(headers) * SB_COL_GAP) - SB_INNER_PADDING
            for i, h in enumerate(headers):
                hs = self.stats_font.render(h, True, (200, 200, 210))
                self.screen.blit(hs, (start_stats_x + i * SB_COL_GAP + (SB_COL_GAP - hs.get_width())//2, SB_START_Y + TEAM_H + 6))
                # Vertical line in sticky header gap
                if i > 0:
                    pygame.draw.line(self.screen, (100, 100, 120), (start_stats_x + i * SB_COL_GAP, SB_START_Y + TEAM_H + 6), (start_stats_x + i * SB_COL_GAP, SB_START_Y + TEAM_H + 6 + SB_HEADER_ROW_H), 1)

        # --- DRAW ORDER ---
        draw_column_content(axis_squads, MARGIN_X, (190, 45, 45))
        draw_column_content(allied_squads, MARGIN_X + SB_COLUMN_WIDTH + COL_GAP, (45, 110, 200))
        
        # Determine actual team names for icons
        axis_name = next(iter(axis_teams.keys()), "Germany")
        allied_name = next(iter(allied_teams.keys()), "US")

        # Sticky headers on top of scrolling content
        draw_sticky_header(MARGIN_X, "AXIS TEAM", (190, 45, 45), axis_name)
        draw_sticky_header(MARGIN_X + SB_COLUMN_WIDTH + COL_GAP, "ALLIED TEAM", (45, 110, 200), allied_name)

        # Scrollbar
        sb_w, sb_h = 8, self.screen_size[1] - 200
        sb_x, sb_y = self.screen_size[0] - 15, 100
        pygame.draw.rect(self.screen, (40, 40, 50, 180), (sb_x, sb_y, sb_w, sb_h), border_radius=4)
        if self.scoreboard_max_scroll > 0:
            th_h = max(40, sb_h * (sb_h / (sb_h + self.scoreboard_max_scroll)))
            th_y = sb_y + (self.scoreboard_scroll_offset / self.scoreboard_max_scroll) * (sb_h - th_h)
            pygame.draw.rect(self.screen, (180, 180, 200), (sb_x, th_y, sb_w, th_h), border_radius=4)

        # TAB Hint
        hint_t = "Press TAB to close"
        hs = self.name_font.render(hint_t, True, (240, 240, 250))
        hw, hh = hs.get_width() + 30, 35
        hr = pygame.Rect(self.screen_size[0] // 2 - hw // 2, 62, hw, hh)
        self.close_stats_rect = hr
        hov = hr.collidepoint(pygame.mouse.get_pos())

        if hov: 
            pass # Handled globally
        else:
            pass
    
        draw_rounded_rect(self.screen, (60, 60, 100, 240) if hov else (40, 40, 60, 220), hr, 10)
        self.screen.blit(hs, (hr.centerx - hs.get_width()//2, hr.centery - hs.get_height()//2))



    def _handle_selection_click(self, mouse_pos):
        """Handle player selection clicks."""
        pass

    def _draw_ui_controls(self, mouse_pos):
        """Draw UI controls: center map, stats, recording, replay toggles."""
        def draw_rounded_rect(surface, color, rect, radius=8):
            pygame.draw.rect(surface, color, rect, border_radius=radius)
        
        MARGIN = 15
        BUTTON_WIDTH = 120
        BUTTON_HEIGHT = 32
        SPACING = 8
        
        # Left Stack (Stats, Center)
        x_left = MARGIN
        y_left = self.screen_size[1] - MARGIN - BUTTON_HEIGHT
        
        # Right Stack (Record, Replays, Return Live)
        x_right = self.screen_size[0] - MARGIN - BUTTON_WIDTH
        y_right = self.screen_size[1] - MARGIN - BUTTON_HEIGHT
        
        def draw_raw_btn(label, rect, is_active=False, alert_color=False):
            is_hover = rect.collidepoint(mouse_pos)
            color = (40, 50, 70, 200)
            if is_hover: color = (60, 80, 120, 220)
            if is_active: color = (60, 100, 60, 220)
            if alert_color: 
                color = (100, 40, 40, 200)
                if is_hover: color = (140, 60, 60, 220)

            bg = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            draw_rounded_rect(bg, color, bg.get_rect(), 6)
            pygame.draw.rect(bg, (100, 120, 150, 180), bg.get_rect(), 2, border_radius=6)
            self.screen.blit(bg, rect.topleft)
            
            txt_surf = self.name_font.render(label, True, (220, 230, 240))
            self.screen.blit(txt_surf, (rect.centerx - txt_surf.get_width()//2, rect.centery - txt_surf.get_height()//2))

        # 0. Global Top Controls (Sessions, Logout)
        y_top = 20
        self.logout_btn_rect = pygame.Rect(self.screen_size[0] - 220, y_top, 100, 35)
        self.sessions_btn_rect = pygame.Rect(self.screen_size[0] - 110, y_top, 100, 35)

        draw_raw_btn("Logout", self.logout_btn_rect, alert_color=True)
        draw_raw_btn("Sessions", self.sessions_btn_rect, self.show_session_manager)

        # 1. Stats (Left)
        self.stats_button_rect = pygame.Rect(x_left, y_left, BUTTON_WIDTH, BUTTON_HEIGHT)
        draw_raw_btn("Statistics", self.stats_button_rect, self.show_scoreboard)
        y_left -= (BUTTON_HEIGHT + SPACING)
        
        # 2. Center Map (Left)
        self.center_button_rect = pygame.Rect(x_left, y_left, BUTTON_WIDTH, BUTTON_HEIGHT)
        draw_raw_btn("Center Map", self.center_button_rect)
        y_left -= (BUTTON_HEIGHT + SPACING)

        # 3. Spawns Toggle (Left)
        self.spawns_toggle_rect = pygame.Rect(x_left, y_left, BUTTON_WIDTH, BUTTON_HEIGHT)
        draw_raw_btn(f"Spawns: {'ON' if self.show_spawns else 'OFF'}", self.spawns_toggle_rect, self.show_spawns)
        y_left -= (BUTTON_HEIGHT + SPACING)

        # 4. Vehicles Toggle (Left)
        self.vehicles_toggle_rect = pygame.Rect(x_left, y_left, BUTTON_WIDTH, BUTTON_HEIGHT)
        draw_raw_btn(f"Vehicles: {'ON' if self.show_vehicles else 'OFF'}", self.vehicles_toggle_rect, self.show_vehicles)
        y_left -= (BUTTON_HEIGHT + SPACING)
        
        # 5. Player Search (Left)
        self.search_button_rect = pygame.Rect(x_left, y_left, BUTTON_WIDTH, BUTTON_HEIGHT)
        draw_raw_btn("Search", self.search_button_rect, self.show_player_search)
        y_left -= (BUTTON_HEIGHT + SPACING)
        
        # 6. Hide UI (Left)
        self.hide_ui_button_rect = pygame.Rect(x_left, y_left, BUTTON_WIDTH, BUTTON_HEIGHT)
        draw_raw_btn("Hide UI (H)", self.hide_ui_button_rect, False)
        y_left -= (BUTTON_HEIGHT + SPACING)
        
        # New Controls
        if self.app_state == "LIVE":
            # 3. Replays Menu (Right)
            self.replays_btn_rect = pygame.Rect(x_right, y_right, BUTTON_WIDTH, BUTTON_HEIGHT)
            draw_raw_btn("Replays", self.replays_btn_rect, self.show_replay_menu)
            y_right -= (BUTTON_HEIGHT + SPACING)
            
            # 4. Record Button (Right)
            self.record_btn_rect = pygame.Rect(x_right, y_right, BUTTON_WIDTH, BUTTON_HEIGHT)
            label = "Stop Rec" if self.recorder.is_recording else "Record"
            draw_raw_btn(label, self.record_btn_rect, self.recorder.is_recording, alert_color=self.recorder.is_recording)
            
            # Recording indicator
            if self.recorder.is_recording:
                if int(time.time() * 2) % 2 == 0:
                    pygame.draw.circle(self.screen, (255, 50, 50), (x_right + BUTTON_WIDTH - 15, self.record_btn_rect.centery), 4)

        elif self.app_state == "REPLAY":
            # Enhanced Replay Controls
            
            # Return Live (Right)
            self.live_btn_rect = pygame.Rect(x_right, y_right, BUTTON_WIDTH, BUTTON_HEIGHT)
            draw_raw_btn("Return Live", self.live_btn_rect, alert_color=True)
            # y_right -= ... if more buttons added

            
            # Control Row: [ -10s ] [ Play/Pause ] [ +10s ]
            # We'll center this row relative to the buttons above or just keep left aligned
            # Left Stack positioning for controls
            
            # Reset curr_y to align with bottom left stack, but higher? 
            # Or just put them in the middle-bottom?
            # Let's keep them bottom-left above center map? No, that's taken.
            # Bottom Center?
            
            # Center of screen
            ctrl_y = self.screen_size[1] - MARGIN - BUTTON_HEIGHT
            ctrl_x = self.screen_size[0] // 2 - 100
            
            btn_w_small = 50
            btn_w_large = 80
            gap = 5
            
            # -10s
            self.rewind_rect = pygame.Rect(ctrl_x, ctrl_y, btn_w_small, BUTTON_HEIGHT)
            draw_raw_btn("-10s", self.rewind_rect)
            
            # Play/Pause
            self.play_pause_rect = pygame.Rect(ctrl_x + btn_w_small + gap, ctrl_y, btn_w_large, BUTTON_HEIGHT)
            label = "Pause" if self.replayer.is_playing else "Play"
            draw_raw_btn(label, self.play_pause_rect, self.replayer.is_playing)
            
            # +10s
            self.forward_rect = pygame.Rect(ctrl_x + btn_w_small + gap + btn_w_large + gap, ctrl_y, btn_w_small, BUTTON_HEIGHT)
            draw_raw_btn("+10s", self.forward_rect)
            
            # curr_y -= (BUTTON_HEIGHT + 15) # Deprecated
            
            # Progress Bar & Time
            # Draw above controls
            
            bar_w = 400
            bar_h = 14
            bar_x = (self.screen_size[0] - bar_w) // 2
            bar_y = ctrl_y - 30 # Above controls
            
            self.replay_bar_rect = pygame.Rect(bar_x, bar_y, bar_w, bar_h)
            
            # Bar Background
            pygame.draw.rect(self.screen, (40, 40, 50), self.replay_bar_rect, border_radius=4)
            pygame.draw.rect(self.screen, (100, 100, 120), self.replay_bar_rect, 1, border_radius=4)
            
            # Progress Fill
            progress = self.replayer.get_progress()
            if progress > 0:
                fill_w = int(bar_w * progress)
                fill_rect = pygame.Rect(bar_x, bar_y, fill_w, bar_h)
                pygame.draw.rect(self.screen, (100, 200, 100), fill_rect, border_radius=4)
            
            # Handle Drag Indicator
            handle_x = bar_x + int(bar_w * progress)
            pygame.draw.circle(self.screen, (220, 220, 220), (handle_x, bar_y + bar_h//2), 8)
            
            # Time Text: Current / Total
            frames = self.replayer.frames
            total_time_str = "00:00"
            curr_time_str = "00:00"
            
            if frames:
                idx = self.replayer.current_frame_index
                if 0 <= idx < len(frames):
                    start_ts = frames[0].get("relative_time", 0)
                    curr_ts = frames[idx].get("relative_time", 0)
                    end_ts = frames[-1].get("relative_time", 0)
                    
                    # Manual formatting to support > 60 minutes
                    curr_min = int(curr_ts // 60)
                    curr_sec = int(curr_ts % 60)
                    curr_time_str = f"{curr_min}:{curr_sec:02}"
                    
                    total_min = int(end_ts // 60)
                    total_sec = int(end_ts % 60)
                    total_time_str = f"{total_min}:{total_sec:02}"

            time_surf = self.bold_font.render(f"{curr_time_str} / {total_time_str}", True, (255, 255, 255))
            # Center time above the bar
            time_x = bar_x + (bar_w - time_surf.get_width()) // 2
            self.screen.blit(time_surf, (time_x, bar_y - 35))

    def _draw_player_search(self, mouse_pos):
        """Draw player search panel with text input and filtered results."""
        WIDTH = 400
        MAX_HEIGHT = 500
        PADDING = 15
        MARGIN = 20
        TITLE_HEIGHT = 30
        INPUT_HEIGHT = 40
        RESULT_HEIGHT = 45
        
        x = MARGIN
        
        # Update search results based on query
        if self.search_query:
            query_lower = self.search_query.lower()
            with self.lock:
                self.search_results = [
                    p for p in self.players
                    if query_lower in p.name.lower()
                ][:10]  # Limit to 10 results
        else:
            self.search_results = []
        
        # Calculate actual height: PADDING + Title + gap + Input + gap + Results + PADDING
        # Cap results count to fit in MAX_HEIGHT
        MORE_INDICATOR_HEIGHT = 25
        max_results_height = MAX_HEIGHT - (PADDING * 2 + TITLE_HEIGHT + 10 + INPUT_HEIGHT + 10 + MORE_INDICATOR_HEIGHT)
        max_results_count = max(0, int(max_results_height / (RESULT_HEIGHT + 5)))
        displayed_results = self.search_results[:max_results_count]
        
        # Calculate results height precisely
        results_total_height = 0
        if displayed_results:
            results_total_height = len(displayed_results) * (RESULT_HEIGHT + 5)
        elif self.search_query:
            results_total_height = 30  # Space for "No players found"
            
        if len(self.search_results) > max_results_count:
            results_total_height += MORE_INDICATOR_HEIGHT
            
        # Add spacing ONLY if there is something to show after the input
        after_input_gap = 10 if (displayed_results or self.search_query) else 0
        
        actual_height = PADDING * 2 + TITLE_HEIGHT + 10 + INPUT_HEIGHT + after_input_gap + results_total_height
        actual_height = min(MAX_HEIGHT, actual_height)
        
        # Position from bottom
        y = self.screen_size[1] - actual_height - MARGIN
        self.search_panel_rect = pygame.Rect(x, y, WIDTH, actual_height)  # Store for click blocking
        
        # Semi-transparent background
        panel_surf = pygame.Surface((WIDTH, actual_height), pygame.SRCALPHA)
        pygame.draw.rect(panel_surf, (25, 30, 40, 240), panel_surf.get_rect(), border_radius=12)
        pygame.draw.rect(panel_surf, (80, 100, 150, 200), panel_surf.get_rect(), 2, border_radius=12)
        self.screen.blit(panel_surf, (x, y))
        
        curr_y = y + PADDING
        
        # Title
        title = self.bold_font.render("Player Search", True, (255, 255, 255))
        self.screen.blit(title, (x + PADDING, curr_y))
        curr_y += title.get_height() + 10
        
        # Input field
        input_rect = pygame.Rect(x + PADDING, curr_y, WIDTH - PADDING * 2, INPUT_HEIGHT)
        self.search_input_rect = input_rect  # Store for click detection
        
        # Input background
        input_color = (50, 60, 80, 255) if self.search_active else (35, 45, 60, 255)
        border_color = (100, 150, 200, 255) if self.search_active else (70, 80, 100, 255)
        pygame.draw.rect(self.screen, input_color, input_rect, border_radius=8)
        pygame.draw.rect(self.screen, border_color, input_rect, 2, border_radius=8)
        
        # Input text
        display_text = self.search_query
        if self.search_active and int(time.time() * 2) % 2 == 0:
            display_text += "|"  # Blinking cursor
        
        if not display_text and not self.search_active:
            # Placeholder text
            placeholder = self.font.render("Type player name...", True, (120, 120, 120))
            self.screen.blit(placeholder, (input_rect.x + 10, input_rect.centery - placeholder.get_height() // 2))
        else:
            # Render text and clip if too long
            max_input_width = input_rect.width - 20
            text_surf = self.font.render(display_text, True, (240, 240, 240))
            
            if text_surf.get_width() > max_input_width:
                # Show end of text by trimming from start
                trim_text = display_text
                while len(trim_text) > 3:
                    test_text = "..." + trim_text[-30:]
                    text_surf = self.font.render(test_text, True, (240, 240, 240))
                    if text_surf.get_width() <= max_input_width:
                        break
                    trim_text = trim_text[1:]
            
            self.screen.blit(text_surf, (input_rect.x + 10, input_rect.centery - text_surf.get_height() // 2))
        
        curr_y += INPUT_HEIGHT + 10
        
        # Results list
        if not displayed_results and self.search_query:
            no_results = self.font.render("No players found", True, (150, 150, 150))
            self.screen.blit(no_results, (x + PADDING, curr_y))
        else:
            self.search_result_rects = {}  # player_id -> (row_rect, button_rect)
            for i, player in enumerate(displayed_results):
                row_rect = pygame.Rect(x + PADDING, curr_y, WIDTH - PADDING * 2, RESULT_HEIGHT)
                is_hover = row_rect.collidepoint(mouse_pos)
                
                # Row background
                row_color = (45, 55, 70, 200) if is_hover else (35, 45, 60, 180)
                pygame.draw.rect(self.screen, row_color, row_rect, border_radius=6)
                
                # Player info
                info_x = row_rect.x + 10
                max_text_width = row_rect.width - 90  # Leave space for button
                
                # Name - truncate if needed
                name_text = player.name
                name_surf = self.bold_font.render(name_text, True, (255, 255, 255))
                while name_surf.get_width() > max_text_width and len(name_text) > 5:
                    name_text = name_text[:-1]
                    name_surf = self.bold_font.render(name_text + "...", True, (255, 255, 255))
                if len(name_text) < len(player.name):
                    name_surf = self.bold_font.render(name_text + "...", True, (255, 255, 255))
                self.screen.blit(name_surf, (info_x, row_rect.y + 5))
                
                # Team and Squad - truncate if needed
                team_color = self.team_colors.get(player.team.lower(), (150, 150, 150))
                squad_name = player.unit or 'No Squad'
                details_text = f"{player.team} | {squad_name} | Lvl {player.level}"
                details_surf = self.name_font.render(details_text, True, team_color)
                
                # Truncate details if too long
                while details_surf.get_width() > max_text_width and len(details_text) > 10:
                    # Try shortening squad name first
                    if len(squad_name) > 8:
                        squad_name = squad_name[:6] + ".."
                        details_text = f"{player.team} | {squad_name} | Lvl {player.level}"
                    else:
                        details_text = details_text[:-1]
                    details_surf = self.name_font.render(details_text, True, team_color)
                
                self.screen.blit(details_surf, (info_x, row_rect.y + 25))
                
                # Select button
                button_width = 70
                button_rect = pygame.Rect(row_rect.right - button_width - 10, row_rect.y + 7, button_width, 30)
                button_hover = button_rect.collidepoint(mouse_pos)
                button_color = (60, 120, 80) if button_hover else (40, 90, 60)
                pygame.draw.rect(self.screen, button_color, button_rect, border_radius=5)
                
                select_text = self.name_font.render("Select", True, (255, 255, 255))
                self.screen.blit(select_text, (button_rect.centerx - select_text.get_width() // 2,
                                               button_rect.centery - select_text.get_height() // 2))
                
                self.search_result_rects[player.id] = (row_rect, button_rect)
                curr_y += RESULT_HEIGHT + 5
            
            # Show indicator if more results exist
            if len(self.search_results) > max_results_count:
                more_text = f"... and {len(self.search_results) - max_results_count} more"
                more_surf = self.name_font.render(more_text, True, (150, 150, 150))
                self.screen.blit(more_surf, (x + PADDING, curr_y))

    def _draw_auth_screen(self, mouse_pos):
        """Draw authentication/login screen with Replay-First support."""
        self.screen.fill((20, 25, 35))
        
        WIDTH, HEIGHT = 500, 700 # Increased height for more space
        x = (self.screen_size[0] - WIDTH) // 2
        y = (self.screen_size[1] - HEIGHT) // 2
        
        panel_rect = pygame.Rect(x, y, WIDTH, HEIGHT)
        
        # Panel
        pygame.draw.rect(self.screen, (30, 35, 50), panel_rect, border_radius=15)
        pygame.draw.rect(self.screen, (60, 80, 120), panel_rect, 2, border_radius=15)
        
        title = self.bold_font.render("Hell Let Loose RCON Login", True, (255, 255, 255))
        self.screen.blit(title, (x + 20, y + 25))
        
        # Replay Folder Button (Moved to top right for better layout)
        self.auth_folder_btn_rect = pygame.Rect(x + WIDTH - 170, y + 23, 150, 30)
        folder_hover = self.auth_folder_btn_rect.collidepoint(mouse_pos)
        f_color = (100, 100, 120) if folder_hover else (60, 65, 85)
        pygame.draw.rect(self.screen, f_color, self.auth_folder_btn_rect, border_radius=8)
        f_text = self.name_font.render("Replays Folder", True, (200, 220, 255))
        self.screen.blit(f_text, (self.auth_folder_btn_rect.centerx - f_text.get_width() // 2,
                                  self.auth_folder_btn_rect.centery - f_text.get_height() // 2))
        
        # Input fields
        labels = [
            ("Name (Internal reference)", "name"),
            ("RCON Host (IP)", "host"),
            ("RCON Port", "port"),
            ("RCON Password", "password"),
            ("CRCON Logs URL (Optional)", "crcon_url"),
            ("CRCON API Token (Optional)", "crcon_token")
        ]
        
        curr_y = y + 80
        self.auth_rects = {} # field -> rect
        
        for label_text, key in labels:
            label_surf = self.name_font.render(label_text, True, (150, 170, 200))
            self.screen.blit(label_surf, (x + 50, curr_y))
            curr_y += 20

            input_rect = pygame.Rect(x + 50, curr_y, WIDTH - 100, 36)
            self.auth_rects[key] = input_rect

            # Use standardized drawing for all fields
            val = self.auth_inputs[key]
            display_val = val if key != "password" else ("*" * len(val))
            is_active = self.auth_active_input == key

            self._draw_text_input_field(
                input_rect,
                display_val,
                self.auth_cursors[key],
                self.auth_selections[key],
                mouse_pos,
                is_active=is_active
            )

            curr_y += 50

        # Save session checkbox
        check_rect = pygame.Rect(x + 50, curr_y, 20, 20)
        self.save_check_rect = check_rect
        pygame.draw.rect(self.screen, (40, 50, 70), check_rect, border_radius=4)
        pygame.draw.rect(self.screen, (100, 150, 255), check_rect, 1, border_radius=4)
        if self.save_session_checked:
            pygame.draw.rect(self.screen, (100, 255, 150), check_rect.inflate(-8, -8), border_radius=2)

        check_label = self.name_font.render("Save session for later", True, (200, 210, 230))
        self.screen.blit(check_label, (check_rect.right + 10, check_rect.y))

        curr_y += 35

        # Action Buttons Row
        btn_width = 190
        btn_gap = 20
        total_btns_w = btn_width * 2 + btn_gap
        btn_x = x + (WIDTH - total_btns_w) // 2

        # Connect Button
        self.auth_connect_rect = pygame.Rect(btn_x, curr_y, btn_width, 45)
        is_hover = self.auth_connect_rect.collidepoint(mouse_pos)
        pygame.draw.rect(self.screen, (60, 150, 100) if is_hover else (50, 120, 80), self.auth_connect_rect, border_radius=10)
        btn_text = self.bold_font.render("CONNECT", True, (255, 255, 255))
        self.screen.blit(btn_text, (self.auth_connect_rect.centerx - btn_text.get_width() // 2,
                                     self.auth_connect_rect.centery - btn_text.get_height() // 2))

        # Watch Replay Button
        self.auth_replay_btn_rect = pygame.Rect(btn_x + btn_width + btn_gap, curr_y, btn_width, 45)
        is_hover_r = self.auth_replay_btn_rect.collidepoint(mouse_pos)
        pygame.draw.rect(self.screen, (150, 100, 60) if is_hover_r else (120, 80, 50), self.auth_replay_btn_rect, border_radius=10)
        btn_text_r = self.bold_font.render("WATCH REPLAY", True, (255, 255, 255))
        self.screen.blit(btn_text_r, (self.auth_replay_btn_rect.centerx - btn_text_r.get_width() // 2,
                                       self.auth_replay_btn_rect.centery - btn_text_r.get_height() // 2))

        # Saved Sessions list toggle (Moved to the bottom, distinct style)
        curr_y += 60
        self.auth_sessions_btn_rect = pygame.Rect(x + (WIDTH-200)//2, curr_y, 200, 35)
        sessions_hover = self.auth_sessions_btn_rect.collidepoint(mouse_pos)
        color = (80, 100, 140) if sessions_hover else (60, 75, 110)
        pygame.draw.rect(self.screen, color, self.auth_sessions_btn_rect, border_radius=8)
        pygame.draw.rect(self.screen, (100, 150, 255), self.auth_sessions_btn_rect, 1, border_radius=8)
        s_text = self.name_font.render("Saved Sessions", True, (255, 255, 255))
        self.screen.blit(s_text, (self.auth_sessions_btn_rect.centerx - s_text.get_width() // 2,
                                  self.auth_sessions_btn_rect.centery - s_text.get_height() // 2))

        # Error message
        if self.auth_error:
            err_surf = self.name_font.render(self.auth_error, True, (255, 100, 100))
            self.screen.blit(err_surf, (x + (WIDTH - err_surf.get_width()) // 2, y + HEIGHT - 35))

    def _draw_session_manager(self, mouse_pos):
        """Draw the in-app session manager UI."""
        # Darken entire background once for any modal
        overlay = pygame.Surface(self.screen_size, pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180)) 
        self.screen.blit(overlay, (0, 0))

        if self.import_overlay_active:
            self._draw_import_overlay(mouse_pos)
            return
        if self.export_overlay_active:
            self._draw_export_overlay(mouse_pos)
            return

        WIDTH, HEIGHT = 600, 500
        x = (self.screen_size[0] - WIDTH) // 2
        y = (self.screen_size[1] - HEIGHT) // 2
        
        pygame.draw.rect(self.screen, (25, 30, 45), (x, y, WIDTH, HEIGHT), border_radius=15)
        pygame.draw.rect(self.screen, (80, 120, 180), (x, y, WIDTH, HEIGHT), 2, border_radius=15)
        
        title = self.bold_font.render("Saved Sessions", True, (255, 255, 255))
        self.screen.blit(title, (x + 30, y + 25))
        
        # Import Button
        self.session_import_btn = pygame.Rect(x + WIDTH - 120, y + 25, 100, 30)
        import_hover = self.session_import_btn.collidepoint(mouse_pos)
        pygame.draw.rect(self.screen, (60, 120, 200) if import_hover else (50, 100, 180), self.session_import_btn, border_radius=6)
        import_text = self.name_font.render("Import", True, (255, 255, 255))
        self.screen.blit(import_text, (self.session_import_btn.centerx - import_text.get_width() // 2, self.session_import_btn.centery - import_text.get_height() // 2))
        
        LIST_Y = y + 75
        ITEM_HEIGHT = 60
        self.session_item_rects = {} # id -> rects tuple
        
        for i, sess in enumerate(self.session_mgr.sessions):
            rect = pygame.Rect(x + 20, LIST_Y + i * (ITEM_HEIGHT + 10), WIDTH - 40, ITEM_HEIGHT)
            is_hover = rect.collidepoint(mouse_pos)
            
            bg_color = (45, 55, 75) if is_hover else (35, 40, 60)
            pygame.draw.rect(self.screen, bg_color, rect, border_radius=8)
            
            # Session info
            name_surf = self.bold_font.render(sess['name'], True, (255, 255, 255))
            self.screen.blit(name_surf, (rect.x + 15, rect.y + 10))
            
            addr_text = f"{sess['host']}:{sess['port']}"
            addr_surf = self.font.render(addr_text, True, (160, 180, 210))
            self.screen.blit(addr_surf, (rect.x + 15, rect.y + 35))
            
            # Buttons (Select, Export, Delete)
            btn_y = rect.y + 15
            
            # Select/Connect
            conn_btn = pygame.Rect(rect.right - 240, btn_y, 80, 30)
            ch = conn_btn.collidepoint(mouse_pos)
            pygame.draw.rect(self.screen, (60, 160, 100) if ch else (50, 130, 80), conn_btn, border_radius=6)
            ct = self.name_font.render("Connect", True, (255, 255, 255))
            self.screen.blit(ct, (conn_btn.centerx - ct.get_width() // 2, conn_btn.centery - ct.get_height() // 2))
            
            # Export (DISABLED if imported)
            exp_btn = pygame.Rect(rect.right - 150, btn_y, 70, 30)
            is_imported = sess.get('is_imported', False)
            
            if is_imported:
                pygame.draw.rect(self.screen, (60, 60, 70), exp_btn, border_radius=6)
                et = self.name_font.render("Export", True, (120, 120, 130))
            else:
                eh = exp_btn.collidepoint(mouse_pos)
                pygame.draw.rect(self.screen, (100, 100, 180) if eh else (80, 80, 150), exp_btn, border_radius=6)
                et = self.name_font.render("Export", True, (255, 255, 255))
            
            self.screen.blit(et, (exp_btn.centerx - et.get_width() // 2, exp_btn.centery - et.get_height() // 2))
            
            # Delete
            del_btn = pygame.Rect(rect.right - 70, btn_y, 60, 30)
            dh = del_btn.collidepoint(mouse_pos)
            pygame.draw.rect(self.screen, (180, 60, 60) if dh else (140, 50, 50), del_btn, border_radius=6)
            dt = self.name_font.render("Delete", True, (255, 255, 255))
            self.screen.blit(dt, (del_btn.centerx - dt.get_width() // 2, del_btn.centery - dt.get_height() // 2))
            
            self.session_item_rects[sess['id']] = (conn_btn, exp_btn, del_btn, is_imported)

        # Close button
        self.session_close_rect = pygame.Rect(x + WIDTH - 40, y + 10, 30, 30)
        pygame.draw.circle(self.screen, (200, 100, 100) if self.session_close_rect.collidepoint(mouse_pos) else (150, 70, 70), 
                           self.session_close_rect.center, 12)
        txt = self.font.render("X", True, (255, 255, 255))
        self.screen.blit(txt, (self.session_close_rect.centerx - txt.get_width() // 2, self.session_close_rect.centery - txt.get_height() // 2))

    def _draw_text_input_field(self, rect, text, cursor, selection, mouse_pos, is_active=True):
        """Helper to draw a styled text input field with horizontal scrolling and clipping."""
        pygame.draw.rect(self.screen, (20, 24, 35), rect, border_radius=6)
        pygame.draw.rect(self.screen, (100, 150, 255) if is_active else (60, 70, 90), rect, 1, border_radius=6)
        
        # Define the inner area where text is visible
        clip_rect = rect.inflate(-20, -10)
        
        # Render full text to a surface
        text_surf = self.font.render(text if text else " ", True, (230, 230, 250))
        cursor_x = self.font.size(text[:cursor])[0]
        
        # Calculate scroll offset (stateless: keep cursor in view)
        # We want cursor_x - scroll_x to be within [0, clip_rect.width]
        # To avoid jitter, we can store scroll per field, but a simple calculation works too:
        max_w = clip_rect.width
        scroll_x = 0
        if cursor_x > max_w:
            scroll_x = cursor_x - max_w + 10 # 10px padding for the cursor

        # Prepare for drawing with clipping
        original_clip = self.screen.get_clip()
        self.screen.set_clip(clip_rect)

        # Draw selection relative to scroll
        if selection is not None:
            s_min, s_max = sorted([cursor, selection])
            if s_min != s_max:
                sel_start_x = self.font.size(text[:s_min])[0]
                sel_end_x = self.font.size(text[:s_max])[0]
                sel_w = sel_end_x - sel_start_x
                
                # Draw if any part is visible
                draw_x = clip_rect.x + sel_start_x - scroll_x
                pygame.draw.rect(self.screen, (40, 80, 150), 
                                 (draw_x, clip_rect.y, sel_w, clip_rect.height))

        # Blit text
        self.screen.blit(text_surf, (clip_rect.x - scroll_x, clip_rect.centery - text_surf.get_height() // 2))
        
        # Draw cursor relative to scroll
        if is_active and int(time.time() * 2) % 2 == 0:
            final_cursor_x = clip_rect.x + cursor_x - scroll_x
            if clip_rect.x <= final_cursor_x <= clip_rect.right:
                pygame.draw.line(self.screen, (255, 255, 255), 
                                 (final_cursor_x, clip_rect.y + 3), 
                                 (final_cursor_x, clip_rect.bottom - 3), 2)
        
        # Restore clip
        self.screen.set_clip(original_clip)

    def _draw_import_overlay(self, mouse_pos):
        """Draw a custom in-app import dialog."""
        # Ensure deeper dimming for sub-overlay if needed, but the main one usually suffices
        # Here we just draw the box
        WIDTH, HEIGHT = 500, 300
        x = (self.screen_size[0] - WIDTH) // 2
        y = (self.screen_size[1] - HEIGHT) // 2
        
        pygame.draw.rect(self.screen, (30, 35, 50), (x, y, WIDTH, HEIGHT), border_radius=12)
        pygame.draw.rect(self.screen, (80, 120, 200), (x, y, WIDTH, HEIGHT), 2, border_radius=12)
        
        title = self.bold_font.render("Import Session", True, (255, 255, 255))
        self.screen.blit(title, (x + 20, y + 20))
        
        # Code Input
        lbl1 = self.name_font.render("Session Code:", True, (160, 170, 190))
        self.screen.blit(lbl1, (x + 20, y + 60))
        self.overlay_input_rect = pygame.Rect(x + 20, y + 80, WIDTH - 40, 36)
        self._draw_text_input_field(self.overlay_input_rect, self.import_input_text, self.import_input_cursor, self.import_selection_start, mouse_pos, is_active=(self.active_overlay_field=="main"))
        
        # Password Input
        lbl2 = self.name_font.render("Decryption Password:", True, (160, 170, 190))
        self.screen.blit(lbl2, (x + 20, y + 125))
        self.overlay_pass_rect = pygame.Rect(x + 20, y + 145, WIDTH - 40, 36)
        # Mask password
        masked_pass = "*" * len(self.import_pass_text)
        self._draw_text_input_field(self.overlay_pass_rect, masked_pass, self.import_pass_cursor, self.import_pass_selection, mouse_pos, is_active=(self.active_overlay_field=="password"))
        
        # Buttons
        self.overlay_confirm_rect = pygame.Rect(x + WIDTH - 110, y + HEIGHT - 50, 90, 35)
        self.overlay_cancel_rect = pygame.Rect(x + WIDTH - 210, y + HEIGHT - 50, 90, 35)
        
        for r, lbl, color, h_color in [(self.overlay_cancel_rect, "Cancel", (60, 65, 80), (80, 85, 100)), 
                                       (self.overlay_confirm_rect, "Import", (40, 140, 80), (60, 180, 120))]:
            h = r.collidepoint(mouse_pos)
            pygame.draw.rect(self.screen, h_color if h else color, r, border_radius=6)
            t = self.name_font.render(lbl, True, (255, 255, 255))
            self.screen.blit(t, (r.centerx - t.get_width() // 2, r.centery - t.get_height() // 2))

        instr = self.font.render("Tab to switch fields", True, (100, 110, 130))
        self.screen.blit(instr, (x + 20, y + HEIGHT - 40))

    def _draw_export_overlay(self, mouse_pos):
        """Draw a custom in-app export dialog for expiry time."""
        WIDTH, HEIGHT = 400, 300
        x = (self.screen_size[0] - WIDTH) // 2
        y = (self.screen_size[1] - HEIGHT) // 2
        
        pygame.draw.rect(self.screen, (35, 40, 55), (x, y, WIDTH, HEIGHT), border_radius=12)
        pygame.draw.rect(self.screen, (100, 100, 180), (x, y, WIDTH, HEIGHT), 2, border_radius=12)
        
        title = self.bold_font.render("Export Session", True, (255, 255, 255))
        self.screen.blit(title, (x + 20, y + 20))
        
        # Time Input
        desc = self.font.render("Expiry time in hours (empty for never):", True, (180, 190, 210))
        self.screen.blit(desc, (x + 20, y + 60))
        self.overlay_input_rect = pygame.Rect(x + 20, y + 80, WIDTH - 40, 36)
        self._draw_text_input_field(self.overlay_input_rect, self.export_input_text, self.export_input_cursor, self.export_selection_start, mouse_pos, is_active=(self.active_overlay_field=="main"))

        # Password Input
        lbl2 = self.name_font.render("Encryption Password (Optional):", True, (180, 190, 210))
        self.screen.blit(lbl2, (x + 20, y + 130))
        self.overlay_pass_rect = pygame.Rect(x + 20, y + 150, WIDTH - 40, 36)
        # Mask password
        masked_pass = "*" * len(self.export_pass_text)
        self._draw_text_input_field(self.overlay_pass_rect, masked_pass, self.export_pass_cursor, self.export_pass_selection, mouse_pos, is_active=(self.active_overlay_field=="password"))
        
        # Buttons
        self.overlay_confirm_rect = pygame.Rect(x + WIDTH - 110, y + HEIGHT - 50, 90, 35)
        self.overlay_cancel_rect = pygame.Rect(x + WIDTH - 210, y + HEIGHT - 50, 90, 35)
        
        for r, lbl, color, h_color in [(self.overlay_cancel_rect, "Cancel", (80, 60, 60), (100, 80, 80)), 
                                       (self.overlay_confirm_rect, "OK", (60, 80, 150), (80, 100, 180))]:
            h = r.collidepoint(mouse_pos)
            pygame.draw.rect(self.screen, h_color if h else color, r, border_radius=6)
            t = self.name_font.render(lbl, True, (255, 255, 255))
            self.screen.blit(t, (r.centerx - t.get_width() // 2, r.centery - t.get_height() // 2))

    def _handle_standard_text_input(self, event):
        """Unified text input handler for all interactive fields (auth, overlays)."""
        if self.show_session_manager:
            if self.import_overlay_active:
                field = self.active_overlay_field
                if field == "main":
                    text = self.import_input_text; cursor = self.import_input_cursor; sel = self.import_selection_start
                else:
                    text = self.import_pass_text; cursor = self.import_pass_cursor; sel = self.import_pass_selection
                scope = "import"
            else:
                field = self.active_overlay_field
                if field == "main":
                    text = self.export_input_text; cursor = self.export_input_cursor; sel = self.export_selection_start
                else:
                    text = self.export_pass_text; cursor = self.export_pass_cursor; sel = self.export_pass_selection
                scope = "export"
        elif self.app_state == "AUTH" and self.auth_active_input:
            text = self.auth_inputs[self.auth_active_input]
            cursor = self.auth_cursors[self.auth_active_input]
            sel = self.auth_selections[self.auth_active_input]
            scope = "auth"
            field = "main" # Dummy
        else:
            return

        def set_state(t, c, s):
            if scope == "import":
                if field == "main":
                    self.import_input_text = t; self.import_input_cursor = c; self.import_selection_start = s
                elif field == "password":
                    self.import_pass_text = t; self.import_pass_cursor = c; self.import_pass_selection = s
            elif scope == "export":
                if field == "main":
                    self.export_input_text = t; self.export_input_cursor = c; self.export_selection_start = s
                elif field == "password":
                    self.export_pass_text = t; self.export_pass_cursor = c; self.export_pass_selection = s
            elif scope == "auth":
                f = self.auth_active_input
                self.auth_inputs[f] = t; self.auth_cursors[f] = c; self.auth_selections[f] = s

        mods = event.mod
        ctrl = mods & (pygame.KMOD_CTRL | pygame.KMOD_META)
        shift = mods & pygame.KMOD_SHIFT

        if event.key == pygame.K_BACKSPACE:
            if sel is not None:
                s_min, s_max = sorted([cursor, sel])
                text = text[:s_min] + text[s_max:]
                cursor = s_min; sel = None
            elif cursor > 0:
                if ctrl: # Delete word
                    new_cursor = cursor
                    while new_cursor > 0 and text[new_cursor-1] == ' ': new_cursor -= 1
                    while new_cursor > 0 and text[new_cursor-1] != ' ': new_cursor -= 1
                    text = text[:new_cursor] + text[cursor:]
                    cursor = new_cursor
                else:
                    text = text[:cursor-1] + text[cursor:]
                    cursor -= 1
        elif event.key == pygame.K_DELETE:
            if sel is not None:
                s_min, s_max = sorted([cursor, sel])
                text = text[:s_min] + text[s_max:]
                cursor = s_min; sel = None
            elif cursor < len(text):
                if ctrl: # Delete word forward
                    new_end = cursor
                    while new_end < len(text) and text[new_end] == ' ': new_end += 1
                    while new_end < len(text) and text[new_end] != ' ': new_end += 1
                    text = text[:cursor] + text[new_end:]
                else:
                    text = text[:cursor] + text[cursor+1:]
        elif event.key == pygame.K_LEFT:
            new_cursor = cursor
            if ctrl: # Word jump
                if new_cursor > 0:
                    while new_cursor > 0 and text[new_cursor-1] == ' ': new_cursor -= 1
                    while new_cursor > 0 and text[new_cursor-1] != ' ': new_cursor -= 1
            else:
                new_cursor = max(0, cursor - 1)
            
            if shift:
                if sel is None: sel = cursor
                cursor = new_cursor
            else:
                if sel is not None and not ctrl: cursor = min(cursor, sel)
                else: cursor = new_cursor
                sel = None
        elif event.key == pygame.K_RIGHT:
            new_cursor = cursor
            if ctrl: # Word jump
                if new_cursor < len(text):
                    while new_cursor < len(text) and text[new_cursor] == ' ': new_cursor += 1
                    while new_cursor < len(text) and text[new_cursor] != ' ': new_cursor += 1
            else:
                new_cursor = min(len(text), cursor + 1)
                
            if shift:
                if sel is None: sel = cursor
                cursor = new_cursor
            else:
                if sel is not None and not ctrl: cursor = max(cursor, sel)
                else: cursor = new_cursor
                sel = None
        elif event.key == pygame.K_HOME:
            if shift:
                if sel is None: sel = cursor
                cursor = 0
            else:
                cursor = 0; sel = None
        elif event.key == pygame.K_END:
            if shift:
                if sel is None: sel = cursor
                cursor = len(text)
            else:
                cursor = len(text); sel = None
        elif event.key == pygame.K_a and ctrl:
            sel = 0; cursor = len(text)
        elif event.key == pygame.K_c and ctrl:
            if sel is not None:
                s_min, s_max = sorted([cursor, sel])
                pygame.scrap.init(); pygame.scrap.put(pygame.SCRAP_TEXT, text[s_min:s_max].encode('utf-8'))
        elif event.key == pygame.K_x and ctrl:
            if sel is not None:
                s_min, s_max = sorted([cursor, sel])
                pygame.scrap.init(); pygame.scrap.put(pygame.SCRAP_TEXT, text[s_min:s_max].encode('utf-8'))
                text = text[:s_min] + text[s_max:]; cursor = s_min; sel = None
        elif event.key == pygame.K_v and ctrl:
            try:
                pygame.scrap.init(); res = pygame.scrap.get(pygame.SCRAP_TEXT)
                if res:
                    pasted = res.decode('utf-8').split('\0')[0]
                    if sel is not None:
                        s_min, s_max = sorted([cursor, sel])
                        text = text[:s_min] + pasted + text[s_max:]
                        cursor = s_min + len(pasted); sel = None
                    else:
                        text = text[:cursor] + pasted + text[cursor:]
                        cursor += len(pasted)
            except: pass
        elif event.key == pygame.K_TAB:
            # Field switching
            if scope in ["import", "export"]:
                self.active_overlay_field = "password" if self.active_overlay_field == "main" else "main"
                return # Skip text processing for Tab
            elif scope == "auth":
                fields = ["host", "port", "password", "name", "crcon_url", "crcon_token"]
                try:
                    curr_idx = fields.index(self.auth_active_input)
                    next_idx = (curr_idx + 1) % len(fields)
                    self.auth_active_input = fields[next_idx]
                except ValueError: self.auth_active_input = "host"
                return
        elif event.unicode and event.unicode.isprintable():
            # If typing with selection, replace selection
            if sel is not None:
                s_min, s_max = sorted([cursor, sel])
                text = text[:s_min] + event.unicode + text[s_max:]
                cursor = s_min + 1; sel = None
            else:
                text = text[:cursor] + event.unicode + text[cursor:]
                cursor += 1
        
        set_state(text, cursor, sel)

    def _try_login(self, host=None, port=None, password=None, crcon_url=None, crcon_token=None, name=None):
        """Attempt to connect to a server and transition to LIVE state."""
        h = host or self.auth_inputs.get("host")
        p = port or self.auth_inputs.get("port")
        pwd = password or self.auth_inputs.get("password")
        url = crcon_url or self.auth_inputs.get("crcon_url")
        token = crcon_token or self.auth_inputs.get("crcon_token")
        srv_name = name or self.auth_inputs.get("name")
        
        if not h or not p or not pwd:
            self.auth_error = "Host, Port, and Password are required."
            return False
            
        try:
            self.auth_error = None
            self.connection_status = "Connecting..."
            
            # Simple validation connect
            new_rcon = HLLRconClient(h, int(p), pwd)
            new_rcon.crcon_ws_url = url
            new_rcon.crcon_api_token = token
            
            # Test connection
            info = new_rcon.get_session_info()
            if not info:
                raise Exception("Failed to retrieve session info. Check your credentials.")
                
            # Success!
            if self.save_session_checked:
                self.session_mgr.add_session(srv_name, h, p, pwd, url, token, auto_connect=True)
            
            self._start_connection(new_rcon)
            return True
            
        except Exception as e:
            self.auth_error = f"Connect failed: {str(e)}"
            self.connection_status = "Disconnected"
            return False

    def _draw_player_card(self, player):
        """Draw a detailed statistics card for the selected player on the right side."""
        WIDTH = 260
        HEIGHT = 380
        MARGIN = 20
        PADDING = 15
        
        x = self.screen_size[0] - WIDTH - MARGIN
        y = (self.screen_size[1] - HEIGHT) // 2
        
        # Background with rounded corners and border
        card_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(card_surface, (20, 25, 35, 235), (0, 0, WIDTH, HEIGHT), border_radius=12)
        pygame.draw.rect(card_surface, (80, 100, 150, 180), (0, 0, WIDTH, HEIGHT), 2, border_radius=12)
        
        self.screen.blit(card_surface, (x, y))
        
        curr_y = y + PADDING
        
        # Player Name & Clan
        name_text = f"[{player.level}] {player.name}"
        if player.clantag:
            name_text = f"[{player.level}] <{player.clantag}> {player.name}"
            
        name_surf = self.bold_font.render(name_text, True, (255, 255, 255))
        # Wrap or truncate name if too long
        if name_surf.get_width() > WIDTH - PADDING * 2:
            name_surf = self.bold_font.render(name_text[:25] + "...", True, (255, 255, 255))
            
        self.screen.blit(name_surf, (x + PADDING, curr_y))
        curr_y += 35
        
        # Role & Squad
        role_label = f"Role: {player.role}"
        squad_label = f"Squad: {player.unit if (player.unit and player.unit != 'None') else 'No Squad'}"
        
        role_surf = self.font.render(role_label, True, (180, 200, 255))
        squad_surf = self.font.render(squad_label, True, (255, 220, 150))
        
        self.screen.blit(role_surf, (x + PADDING, curr_y))
        curr_y += 24
        self.screen.blit(squad_surf, (x + PADDING, curr_y))
        curr_y += 40
        
        # Divider
        pygame.draw.line(self.screen, (60, 70, 90), (x + PADDING, curr_y), (x + WIDTH - PADDING, curr_y), 1)
        curr_y += 20
        
        # Stats Grid
        def draw_stat(label, value, cx, cy, color=(230, 230, 240)):
            l_surf = self.name_font.render(label, True, (140, 140, 150))
            v_surf = self.bold_font.render(str(value), True, color)
            self.screen.blit(l_surf, (cx, cy))
            self.screen.blit(v_surf, (cx + (80 - v_surf.get_width()) // 2, cy + 18)) # Centered within 80px width
            
        # Row 1: Kills, Deaths, K/D
        kd_ratio = player.kills / player.deaths if player.deaths > 0 else player.kills
        draw_stat("KILLS", player.kills, x + PADDING, curr_y)
        draw_stat("DEATHS", player.deaths, x + PADDING + 80, curr_y)
        draw_stat("K/D", f"{kd_ratio:.2f}", x + PADDING + 170, curr_y, (100, 255, 100) if kd_ratio >= 1 else (255, 120, 120))
        curr_y += 60
        
        # Row 2: Combat, Offense
        draw_stat("COMBAT", player.combat_score, x + PADDING, curr_y)
        draw_stat("OFFENSE", player.offense_score, x + PADDING + 120, curr_y)
        curr_y += 60
        
        # Row 3: Defense, Support
        draw_stat("DEFENSE", player.defense_score, x + PADDING, curr_y)
        draw_stat("SUPPORT", player.support_score, x + PADDING + 120, curr_y)
        curr_y += 65
        
        # Footer
        footer_text = "Click map to deselect"
        footer_surf = self.name_font.render(footer_text, True, (110, 110, 120))
        self.screen.blit(footer_surf, (x + (WIDTH - footer_surf.get_width()) // 2, y + HEIGHT - 25))



    def resource_path(self, relative_path):
        """ Get absolute path to resource, works for dev and for PyInstaller """
        import sys
        try:
            # PyInstaller creates a temp folder and stores path in _MEIPASS
            base_path = sys._MEIPASS
        except Exception:
            base_path = os.path.abspath(".")
        return os.path.join(base_path, relative_path)

    def _load_assets(self):
        assets_base = self.resource_path("assets")
        roles_dir = os.path.join(assets_base, "roles")
        teams_dir = os.path.join(assets_base, "teams")
        if not os.path.exists(teams_dir):
            teams_dir = os.path.join(assets_base, "teams")

        # Fallback role mapping handled in run loop via loadout keywords if needed
        # Or using ROLE_ID_KEY_MAP
        
        if os.path.exists(roles_dir):
            for file_name in os.listdir(roles_dir):
                if file_name.endswith(".png"):
                    role_id = file_name.replace(".png", "").lower()
                    try:
                        self.role_icons[role_id] = pygame.image.load(os.path.join(roles_dir, file_name)).convert_alpha()
                    except: pass

        team_files = {
        "Germany": "ger.webp", "DAK": "ger.webp",
        "US": "us.webp",
        "Soviet": "rus.webp",
        "Great Britain": "gb.webp", "8th Army": "gb.webp"
    }
        if os.path.exists(teams_dir):
            for team, filename in team_files.items():
                path = os.path.join(teams_dir, filename)
                if os.path.exists(path):
                    try:
                        self.team_icons[team] = pygame.image.load(path).convert_alpha()
                    except: pass

        ranks_dir = os.path.join(assets_base, "image", "ranks")
        if not os.path.exists(ranks_dir):
            ranks_dir = os.path.join(assets_base, "ranks")
            
        if os.path.exists(ranks_dir):
            rank_files = sorted([f for f in os.listdir(ranks_dir) if f.endswith(".webp") or f.endswith(".png")])
            for i, f in enumerate(rank_files):
                try:
                    self.rank_icons[i] = pygame.image.load(os.path.join(ranks_dir, f)).convert_alpha()
                except: pass

        self.spawn_icons = {}
        spawns_dir = os.path.join(assets_base, "spawns")
        if os.path.exists(spawns_dir):
            for f in ["garrison.png", "outpost.png"]:
                path = os.path.join(spawns_dir, f)
                if os.path.exists(path):
                    try:
                        name = f.split(".")[0]
                        self.spawn_icons[name] = pygame.image.load(path).convert_alpha()
                    except: pass

    def _get_tinted_icon(self, icon: pygame.Surface, color: tuple) -> pygame.Surface:
        tinted = icon.copy()
        tinted.fill(color, special_flags=pygame.BLEND_RGBA_MULT)
        return tinted

    def _load_map(self, map_name: str):
        if not map_name or map_name == self.current_map_name:
            return
            
        map_data = resolve_map_data(map_name)
        fname = f"{map_data.shortname.lower()}.png"
        file_path = self.resource_path(os.path.join("assets", "tacmaps", fname))
        
        logger.info(f"Loading map: {map_name} (shortname: {map_data.shortname})")

        if not os.path.exists(file_path):
            alt_path = self.resource_path(os.path.join("maps", fname))
            if os.path.exists(alt_path):
                file_path = alt_path

        if os.path.exists(file_path):
            try:
                self.map_image = pygame.image.load(file_path).convert()
                self.current_map_name = map_name
                self.zoom = 1.0
                self.pan_offset = [0, 0]
                # Force reset of caches
                self._map_bg_cache = None
                self._grid_surface = None
                self._overlay_surface = None
                logger.info(f"Successfully loaded map image: {file_path}")
            except Exception as e:
                logger.error(f"Failed to load map image {file_path}: {e}")
        else:
            # Emergency fuzzy search in assets/tacmaps
            try:
                search_dir = self.resource_path(os.path.join("assets", "tacmaps"))
                if os.path.exists(search_dir):
                    search_name = map_data.shortname.lower()
                    for f in os.listdir(search_dir):
                        if f.lower().startswith(search_name) and f.lower().endswith((".png", ".webp")):
                            self.map_image = pygame.image.load(os.path.join(search_dir, f)).convert()
                            self.current_map_name = map_name
                            self.zoom = 1.0
                            self.pan_offset = [0, 0]
                            self._map_bg_cache = None
                            logger.info(f"Loaded map via fuzzy search: {f}")
                            return
            except: pass
            logger.warning(f"Map file not found: {file_path}")

    def _world_to_pixel(self, x: float, y: float) -> tuple:
        norm_x = (x + WORLD_LIMIT) / (2 * WORLD_LIMIT)
        norm_y = (y + WORLD_LIMIT) / (2 * WORLD_LIMIT)
        return norm_x, norm_y

    def _apply_camera(self, px: int, py: int, draw_area: tuple) -> tuple:
        cx, cy = draw_area[0] + draw_area[2] // 2, draw_area[1] + draw_area[3] // 2
        rel_x = px - self.screen_size[0] // 2
        rel_y = py - self.screen_size[1] // 2
        final_x = cx + int((rel_x + self.pan_offset[0]) * self.zoom)
        final_y = cy + int((rel_y + self.pan_offset[1]) * self.zoom)
        return final_x, final_y

    def update_data(self):
        """Background thread for polling data."""
        while self.running:
            try:
                if self.app_state == "AUTH":
                    time.sleep(0.5)
                    continue

                # Prune tombstones using current simulation/real clock
                with self.lock:
                    data_now = self.current_data_timestamp
                    self.dead_tombstones = {k: v for k, v in self.dead_tombstones.items() if data_now - v < 6.0}

                if self.app_state == "REPLAY":
                    # Replay is otherwise handled SYNCHRONOUSLY in the run() loop
                    time.sleep(0.5)
                    continue

                players = []
                session = None

                if self.app_state == "LIVE":
                    players = self.rcon.get_players()
                    session = self.rcon.get_session_info()
                    
                    if session and self.recorder.is_recording:
                        # Map change detection for the recorder
                        if self.current_map_name and session.map_name != self.current_map_name:
                            logger.info(f"Map change detected during recording: {self.current_map_name} -> {session.map_name}. Splitting recording.")
                            self.recorder.stop_recording()
                            self.recorder.start_recording(session.map_name)

                    if self.recorder.is_recording:
                        with self.chat_lock:
                            chat_snap = list(self.chat_feed)
                        with self.kill_feed_lock:
                            kill_snap = list(self.kill_feed)
                        self.recorder.record_frame(players, session, chat_snap, kill_snap)

                    # Track spawns and vehicles
                    self.spawn_tracker.track_players(self.prev_players_map, players)
                    self.prev_players_map = {str(p.id): p for p in players}
                    self.detected_vehicles = self._detect_vehicles(players)

                    replay_interval = 1.2
                    now = time.time()
                else:
                    now = time.time()
                    replay_interval = 1.0 # Default fallback for other modes
                
                with self.lock:
                    if session:
                        # Reset spawns on map change
                        if self.session_info and self.session_info.map_name != session.map_name:
                             logger.info(f"Map changed: {self.session_info.map_name} -> {session.map_name}. Clearing spawns.")
                             self.spawn_tracker.spawns = []
                        
                        self.session_info = session
                        self._load_map(session.map_name)
                    
                    should_update = True
                    if not players:
                        if self.app_state == "LIVE" and session:
                             if session.player_count > 0: should_update = False
                        elif self.app_state == "LIVE" and session is None:
                            should_update = False

                    if should_update:
                        self.players = players
                        # Update team cache
                        for p in players:
                            self.team_cache[p.name.lower()] = p.team
                    
                    new_interp = {}
                    for p in players:
                        if not p.position.is_spawned(): continue
                        if str(p.id) in self.dead_tombstones or str(p.name) in self.dead_tombstones:
                            continue
                        
                        prev = self.interpolation_data.get(p.id)
                        target_pos = (p.position.x, p.position.y)
                        
                        if prev and prev['target_pos'] == target_pos:
                            # Position hasn't changed, keep the previous interpolation state
                            # so it can finish smoothly.
                            new_interp[p.id] = prev
                            # Update the player object though (scores etc)
                            new_interp[p.id]['player'] = p
                        elif prev:
                            new_interp[p.id] = {
                                'player': p,
                                'start_pos': prev['display_pos'],
                                'target_pos': target_pos,
                                'start_time': now,
                                'duration': replay_interval,
                                'display_pos': prev['display_pos']
                            }
                        else:
                            new_interp[p.id] = {
                                'player': p,
                                'start_pos': target_pos,
                                'target_pos': target_pos,
                                'start_time': now,
                                'duration': replay_interval,
                                'display_pos': target_pos
                            }
                    self.interpolation_data = new_interp
                    self.last_update_time = now
                    
                    self._determine_sides(players, session)

            except Exception as e:
                logger.error(f"Update error: {e}")
            
            # Use faster update rate for smoother replay interpolation and reactive UI
            if self.app_state == "REPLAY":
                # Background thread just rests during replay
                time.sleep(1.0)
            else:
                time.sleep(0.5)

    def _determine_sides(self, players: List[Player], session: Optional[SessionInfo]):
        """Determine which team starts at which side of the map based on player positions."""
        if not session:
             return
             
        map_data = resolve_map_data(session.map_name)
        is_vertical = map_data.orientation == Orientation.VERTICAL
        
        axis_pos = []
        allied_pos = []
        for p in players:
            if not p.position.is_spawned(): continue
            t = p.team.lower()
            if any(x in t for x in ['germany', 'axis', 'dak']): axis_pos.append((p.position.x, p.position.y))
            elif any(x in t for x in ['us', 'allies', 'soviet', 'britain', 'uk']): allied_pos.append((p.position.x, p.position.y))
            
        old_side = self._axis_is_start

        # Determining axis start
        current_axis_is_start = None
        
        # 1. Both teams present (Ideal)
        if axis_pos and allied_pos:
            ax_avg = statistics.mean(p[1 if is_vertical else 0] for p in axis_pos)
            al_avg = statistics.mean(p[1 if is_vertical else 0] for p in allied_pos)
            current_axis_is_start = ax_avg < al_avg
        
        # 2. Only Axis present (Fallback)
        elif axis_pos:
            # Heuristic: If we only have axis, we can't be sure, but we can try validation if needed.
            # For now, remain None unless we have solid proof.
            pass 
            
        if current_axis_is_start is not None:
            if self.cached_map_for_sides != session.map_name:
                self.side_determination_history = []
                self.cached_map_for_sides = session.map_name
                logger.debug(f"Reset side history for map: {session.map_name}")
                
            self.side_determination_history.append(current_axis_is_start)
            if len(self.side_determination_history) > self.SIDE_HISTORY_SIZE:
                self.side_determination_history.pop(0)
                
            history_len = len(self.side_determination_history)
            if history_len > 0:
                true_count = sum(self.side_determination_history)
                # Immediate initial determination if None
                if self._axis_is_start is None:
                     self._axis_is_start = (true_count / history_len) >= 0.5
                # Consensus logic
                elif history_len >= 5:
                    if true_count == history_len: self._axis_is_start = True
                    elif true_count == 0: self._axis_is_start = False
                    elif history_len >= 15:
                        ratio = true_count / history_len
                        if ratio >= 0.8: self._axis_is_start = True
                        elif ratio <= 0.2: self._axis_is_start = False

        # Fallback if still None after some time (e.g. Map changed but no players spawned yet)
        if self._axis_is_start is None:
             # Default to True (Axis Start/Top) as a safe bet for most Offensive maps or Warfare
             self._axis_is_start = True
        
        if old_side != self._axis_is_start:
            # Determine history_len safely
            history_len = len(self.side_determination_history) if hasattr(self, 'side_determination_history') else 0
            logger.info(f"Side determination updated: Axis is {'at START' if self._axis_is_start else 'at END'} (Vertical: {is_vertical}, Samples: {history_len})")

    def _detect_vehicles(self, players: List[Player]) -> List[Dict[str, Any]]:
        vehicles = []
        # Group players by (team, unit, position)
        groups = {}
        for p in players:
            if not p.position.is_spawned(): continue
            if not p.unit: continue
            
            # Use tuple of (x,y) for position grouping
            # HLL coords are precise, identical coords usually mean same vehicle
            pos_key = (round(p.position.x, 1), round(p.position.y, 1))
            key = (p.team, p.unit, pos_key)
            
            if key not in groups:
                groups[key] = []
            groups[key].append(p)
            
        for key, p_list in groups.items():
            if len(p_list) >= 2:
                team, unit, pos = key
                
                # Refined categorization based on roles
                role_ids = {p.role_id for p in p_list}
                
                v_type = "transport"
                icon_key = "truck" # We'll check if we have icons
                
                # Tanker roles: 11 (Crewman), 12 (Tank Commander)
                if any(rid in {11, 12} for rid in role_ids):
                    v_type = "armor"
                    icon_key = "armor"
                # Artillery roles: 14, 15, 16
                elif any(rid in {14, 15, 16} for rid in role_ids):
                    v_type = "artillery"
                    icon_key = "artilleryobserver" # or generic artillery
                
                
                vehicles.append({
                    'pos': pos,
                    'team': team,
                    'unit': unit,
                    'type': v_type,
                    'icon_key': icon_key,
                    'players': p_list
                })
        
        # Cache hidden player IDs (ensure strings)
        self.vehicle_player_ids = set()
        for v in vehicles:
            for p in v['players']:
                self.vehicle_player_ids.add(str(p.id))
                
        return vehicles

    def _sync_replay_state(self):
        """Perform a synchronous state update for REPLAY mode."""
        prev_idx = self.last_replay_index
        self.replayer.update()
        current_idx = self.replayer.current_frame_index
        current_filename = self.replayer.loaded_filename
        
        # 1. Detect Seeks, frame changes, or new recording loaded
        is_new_file = current_filename != self.last_replay_filename
        if current_idx == prev_idx and not is_new_file:
             # State hasn't changed
             return

        # Detect Seeks (Significant jumps or rewinds) or filename change
        is_seek = (is_new_file or 
                   current_idx < prev_idx or 
                   abs(current_idx - prev_idx) > 50)
        
        if is_seek:
            if is_new_file:
                logger.info(f"New recording detected in viewer: {current_filename}")
                self.last_replay_filename = current_filename

            logger.info(f"Replay seek/reset detected. Clearing state. (Frame {prev_idx} -> {current_idx})")
            with self.kill_feed_lock: self.kill_feed = []
            with self.chat_lock: self.chat_feed = []
            self.processed_replay_events.clear()
            with self.lock:
                 self.dying_players = {}
                 self.active_bullets = []
                 self.dead_tombstones = {}
                 self.interpolation_data = {}
                 self.spawn_tracker.spawns = []
                 self.prev_players_map = {}
        
        self.last_replay_index = current_idx
        players, session, replay_chat, replay_kills, f_time, next_time, next_players = self.replayer.get_current_data()
        replay_interval = next_time - f_time
        if replay_interval <= 0: replay_interval = 0.5 # Sensible default if next_time == f_time

        with self.lock:
            if session:
                self.session_info = session
                self._load_map(session.map_name)
            
            self.players = players
            for p in players:
                self.team_cache[p.name.lower()] = p.team
            
            # Create a lookup for next frame positions
            next_positions = {p.id: (p.position.x, p.position.y) for p in next_players if p.position.is_spawned()}

            # --- CONTINUOUS INTERPOLATION ---
            new_interp = {}
            for p in players:
                if not p.position.is_spawned(): continue
                if str(p.id) in self.dead_tombstones or str(p.name) in self.dead_tombstones:
                    continue
                
                prev = self.interpolation_data.get(p.id)
                # target is the NEXT frame position if available
                target_pos = next_positions.get(p.id, (p.position.x, p.position.y))
                
                if prev and not is_seek:
                    # Inherit current display position to ensure CONTINUITY
                    new_interp[p.id] = {
                        'player': p,
                        'start_pos': prev['display_pos'],
                        'target_pos': target_pos,
                        'start_time': f_time,
                        'duration': replay_interval,
                        'display_pos': prev['display_pos']
                    }
                else:
                    # New player or seek - snap to start
                    new_interp[p.id] = {
                        'player': p,
                        'start_pos': (p.position.x, p.position.y),
                        'target_pos': target_pos,
                        'start_time': f_time,
                        'duration': replay_interval,
                        'display_pos': (p.position.x, p.position.y)
                    }
            self.interpolation_data = new_interp
            self.last_update_time = f_time
            
            # Ensure sides are determined in REPLAY mode as well
            self._determine_sides(players, session)

            # Track spawns and vehicles in replay
            self.spawn_tracker.track_players(self.prev_players_map, players)
            self.prev_players_map = {str(p.id): p for p in players}
            self.detected_vehicles = self._detect_vehicles(players)

        # --- TRIGGER EVENTS (Process ALL intermediate frames) ---
        import copy
        triggered_count = 0
        
        # If we skipped frames, we should ideally check ALL of them for events.
        # But for the killfeed, checking EVERY frame is crucial if the interval is large.
        start_scan_idx = prev_idx + 1 if not is_seek else current_idx
        if start_scan_idx < 0: start_scan_idx = 0
        
        for idx in range(start_scan_idx, current_idx + 1):
            _, _, f_chat, f_kills, _ = self.replayer._parse_frame(idx)
            
            for k in f_kills:
                k_name = k.get('player') or k.get('player_name_1', 'Unknown')
                v_name = (k.get('player2') or k.get('player_name_2') or 
                         k.get('message', '').split(' killed ')[-1].split(' with ')[0].strip())
                e_time = k.get('entry_time') or k.get('timestamp') or 0.0
                
                # Robust key for deduplication
                key = ("KILL", k_name, v_name, round(e_time, 2))
                if key not in self.processed_replay_events:
                    self.processed_replay_events.add(key)
                    self._on_kill(copy.deepcopy(k), is_replay=True)
                    triggered_count += 1
                    
            for c in f_chat:
                c_name = c.get('player', 'Unknown')
                c_msg = c.get('message', '')
                e_time = c.get('entry_time') or c.get('timestamp') or 0.0
                
                key = ("CHAT", c_name, c_msg, round(e_time, 2))
                if key not in self.processed_replay_events:
                    self.processed_replay_events.add(key)
                    self._on_chat(copy.deepcopy(c), is_replay=True)
                    triggered_count += 1
        
        if triggered_count > 0:
            logger.info(f"Triggered {triggered_count} replay events across frames {start_scan_idx}-{current_idx}")

    def _update_cursor(self, mouse_pos):
        """Update system cursor based on hover state of interactive elements."""
        is_hovering = False
        
        # Helper to check a single rect
        def check(rect):
            return rect and rect.collidepoint(mouse_pos)
            
        # Helper to check a dict of rects
        def check_dict(rect_dict):
            for r in rect_dict.values():
                if isinstance(r, tuple): # Handle tuple of rects (like session items)
                    for sub_r in r:
                        if isinstance(sub_r, pygame.Rect) and sub_r.collidepoint(mouse_pos): return True
                elif isinstance(r, pygame.Rect) and r.collidepoint(mouse_pos): return True
            return False

        # 1. Overlay Priority
        if self.show_session_manager:
            if self.import_overlay_active or self.export_overlay_active:
                if check(self.overlay_confirm_rect) or check(self.overlay_cancel_rect): is_hovering = True
                if check(self.overlay_input_rect) or (hasattr(self, 'overlay_pass_rect') and check(self.overlay_pass_rect)): 
                     pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_IBEAM)
                     return
            
            if not is_hovering:
                if check(self.session_close_rect) or check(self.session_import_btn): is_hovering = True
                elif check_dict(self.session_item_rects): is_hovering = True
                
        elif self.show_player_search:
            if check(self.search_input_rect): 
                pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_IBEAM)
                return
            if hasattr(self, 'search_result_rects'):
                for _, (row, btn) in self.search_result_rects.items():
                    if btn.collidepoint(mouse_pos): is_hovering = True; break
                    
        elif self.show_replay_menu:
             if check(self.replay_menu_close_rect) or check(self.replay_folder_btn_rect): is_hovering = True
             elif hasattr(self, 'replay_play_buttons') and any(r.collidepoint(mouse_pos) for r, _ in self.replay_play_buttons.values()): is_hovering = True

        elif self.show_scoreboard:
             if check(self.close_stats_rect): is_hovering = True
             elif check_dict(self.scoreboard_player_rects): is_hovering = True

        # 2. Main App States
        if not is_hovering:
            if self.app_state == "AUTH":
                if check(self.auth_connect_rect) or check(self.auth_replay_btn_rect) or check(self.auth_sessions_btn_rect) or check(self.auth_folder_btn_rect) or check(self.save_check_rect):
                    is_hovering = True
                # Check auth inputs
                if hasattr(self, 'auth_rects') and check_dict(self.auth_rects):
                    pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_IBEAM)
                    return
            else:
                # LIVE / REPLAY Main UI
                ui_buttons = [
                    self.logout_btn_rect, self.sessions_btn_rect,
                    self.stats_button_rect, self.center_button_rect,
                    self.spawns_toggle_rect, self.vehicles_toggle_rect,
                    self.search_button_rect, self.replays_btn_rect,
                    self.record_btn_rect, self.live_btn_rect,
                    self.play_pause_rect, self.rewind_rect, self.forward_rect,
                    self.replay_bar_rect
                ]
                if any(check(r) for r in ui_buttons):
                    is_hovering = True
                
                # Map Icons (Players)
                if not is_hovering and not self.show_scoreboard and self.map_image:
                    # Need map geometry (same as in loop)
                    img_rect = self.map_image.get_rect()
                    base_scale = min(self.screen_size[0] / img_rect.width, self.screen_size[1] / img_rect.height)
                    draw_w = int(img_rect.width * base_scale * self.zoom)
                    draw_h = int(img_rect.height * base_scale * self.zoom)
                    offset_x = (self.screen_size[0] - draw_w) // 2 + int(self.pan_offset[0] * self.zoom)
                    offset_y = (self.screen_size[1] - draw_h) // 2 + int(self.pan_offset[1] * self.zoom)
                    
                    for p_id, data in self.interpolation_data.items():
                        if 'display_pos' not in data: continue
                        nx, ny = self._world_to_pixel(data['display_pos'][0], data['display_pos'][1])
                        # 30x30 hitbox centered
                        if pygame.Rect(offset_x + int(nx*draw_w)-15, offset_y + int(ny*draw_h)-15, 30, 30).collidepoint(mouse_pos):
                            is_hovering = True; break

        if is_hovering:
            pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_HAND)
        else:
            pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_ARROW)

    def run(self):
        """Main application loop."""
        pygame.key.set_repeat(300, 30)
        try: pygame.scrap.init()
        except: pass

        update_thread = threading.Thread(target=self.update_data, daemon=True)
        update_thread.start()
        
        while self.running:
            # Caption and Session logic moved to snapshot in run() loop to avoid multiple locks
            pass

            mouse_pos = pygame.mouse.get_pos()
            
            # --- Pre-calculate map constants for interaction ---
            img_rect = self.map_image.get_rect() if self.map_image else None
            if img_rect:
                base_scale = min(self.screen_size[0] / img_rect.width, self.screen_size[1] / img_rect.height)
                draw_w = int(img_rect.width * base_scale * self.zoom)
                draw_h = int(img_rect.height * base_scale * self.zoom)
                offset_x = (self.screen_size[0] - draw_w) // 2 + int(self.pan_offset[0] * self.zoom)
                offset_y = (self.screen_size[1] - draw_h) // 2 + int(self.pan_offset[1] * self.zoom)
                draw_area = (offset_x, offset_y, draw_w, draw_h)
            else:
                draw_area = (0, 0, self.screen_size[0], self.screen_size[1])

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    logger.info("Closing application...")
                    self.running = False
                    pygame.quit()
                    os._exit(0)
                elif event.type == pygame.VIDEORESIZE:
                    self.screen_size = event.size
                    self.screen = pygame.display.set_mode(self.screen_size, pygame.RESIZABLE)
                
                # --- GLOBAL MODAL: SESSION MANAGER ---
                elif self.show_session_manager:
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        e_pos = event.pos
                        if self.session_close_rect.collidepoint(e_pos):
                            self.show_session_manager = False
                        elif self.session_import_btn.collidepoint(e_pos):
                            self.import_overlay_active = True
                            self.import_input_text = ""
                            self.import_input_cursor = 0
                        elif self.import_overlay_active or self.export_overlay_active:
                            if self.overlay_input_rect.collidepoint(e_pos):
                                self.active_overlay_field = "main"
                            elif hasattr(self, 'overlay_pass_rect') and self.overlay_pass_rect.collidepoint(e_pos):
                                self.active_overlay_field = "password"
                            elif self.overlay_confirm_rect.collidepoint(e_pos):
                                if self.import_overlay_active:
                                    try:
                                        data = self.session_mgr.import_session(
                                            self.import_input_text, 
                                            self.import_pass_text if self.import_pass_text else "hll-geofences"
                                        )
                                        if data:
                                            # Filter out 'id' if present, as add_session generates its own
                                            import_data = {k: v for k, v in data.items() if k != 'id'}
                                            self.session_mgr.add_session(**import_data)
                                            self.import_overlay_active = False
                                            self.ui_notification = "Session imported successfully!"
                                            self.ui_notification_time = time.time()
                                        else:
                                            self.ui_notification = "Invalid session code"
                                            self.ui_notification_time = time.time()
                                    except Exception as e:
                                        self.ui_notification = f"Import error: {str(e)}"
                                        self.ui_notification_time = time.time()
                                else: # Export
                                    try:
                                        hours = int(self.export_input_text) if self.export_input_text.strip() else None
                                        enc = self.session_mgr.export_session(
                                            self.export_session_id, 
                                            self.export_pass_text if self.export_pass_text else "hll-geofences", 
                                            expiry_hours=hours
                                        )
                                        pygame.scrap.init()
                                        pygame.scrap.put(pygame.SCRAP_TEXT, enc.encode('utf-8'))
                                        self.export_overlay_active = False
                                        self.ui_notification = "Export code copied to clipboard!"
                                        self.ui_notification_time = time.time()
                                    except Exception as e:
                                        self.ui_notification = f"Export Error: {str(e)}"
                                        self.ui_notification_time = time.time()
                            elif self.overlay_cancel_rect.collidepoint(e_pos):
                                self.import_overlay_active = self.export_overlay_active = False
                        elif self.session_item_rects:
                            # Debug: Ensure we are running the updated code
                            # print(f"DEBUG: Session items: {len(self.session_item_rects)}")
                            for s_id, (conn_rect, exp_btn, del_btn, is_imported) in self.session_item_rects.items():
                                if conn_rect.collidepoint(e_pos):
                                    sess = next((s for s in self.session_mgr.sessions if s['id'] == s_id), None)
                                    if sess:
                                        from src.rcon_client import HLLRconClient
                                        rcon = HLLRconClient(sess['host'], int(sess['port']), sess['password'])
                                        if sess.get('crcon_url'):
                                            rcon.crcon_ws_url = sess['crcon_url']
                                            rcon.crcon_api_token = sess.get('crcon_token', "")
                                        self.connection_status = "Connecting..."
                                        self.show_session_manager = False
                                        def _do_connect(r=rcon):
                                            try:
                                                r.connect()
                                                self._start_connection(r)
                                            except Exception as e:
                                                logger.error(f"Session connect failed: {e}")
                                                self.connection_status = "Disconnected"
                                                self.connection_error = str(e)
                                                self.app_state = "AUTH"
                                                self.auth_error = f"Connect failed: {e}"
                                        threading.Thread(target=_do_connect, daemon=True).start()
                                    break
                                elif exp_btn.collidepoint(e_pos) and not is_imported:
                                    self.export_overlay_active = True
                                    self.export_session_id = s_id
                                    self.export_session_id = s_id
                                    self.export_input_text = "24"
                                    self.export_input_cursor = 2
                                    self.export_selection_start = None
                                    self.export_pass_text = ""
                                    self.export_pass_cursor = 0
                                    self.export_pass_selection = None
                                    self.active_overlay_field = "main"
                                    break
                                elif del_btn.collidepoint(e_pos):
                                    self.session_mgr.delete_session(s_id)
                                    break
                        else:
                            # Click outside the main panel to close (WIDTH=600, HEIGHT=500)
                            mw = (self.screen_size[0] - 600) // 2
                            mh = (self.screen_size[1] - 500) // 2
                            if not pygame.Rect(mw, mh, 600, 500).collidepoint(e_pos):
                                self.show_session_manager = False
                                    
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_ESCAPE:
                            if self.import_overlay_active or self.export_overlay_active:
                                self.import_overlay_active = self.export_overlay_active = False
                            else:
                                self.show_session_manager = False
                        elif self.import_overlay_active or self.export_overlay_active:
                            if event.key == pygame.K_RETURN:
                                # Trigger confirm click logic
                                if self.import_overlay_active and self.import_input_text:
                                    try:
                                        data = self.session_mgr.import_session(self.import_input_text, "hll-geofences")
                                        if data:
                                            import_data = {k: v for k, v in data.items() if k != 'id'}
                                            self.session_mgr.add_session(**import_data)
                                            self.import_overlay_active = False
                                    except: pass
                                elif self.export_overlay_active:
                                    try:
                                        hours = int(self.export_input_text) if self.export_input_text.strip() else None
                                        enc = self.session_mgr.export_session(self.export_session_id, "hll-geofences", expiry_hours=hours)
                                        pygame.scrap.init(); pygame.scrap.put(pygame.SCRAP_TEXT, enc.encode('utf-8'))
                                        self.export_overlay_active = False
                                        self.ui_notification = "Session code copied to clipboard!"
                                        self.ui_notification_time = time.time()
                                    except: pass
                            else:
                                self._handle_standard_text_input(event)
                                
                # --- AUTH STATE EVENTS ---
                elif self.app_state == "AUTH":
                    if event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_TAB:
                            keys = ["name", "host", "port", "password", "crcon_url", "crcon_token"]
                            if self.auth_active_input in keys:
                                idx = (keys.index(self.auth_active_input) + 1) % len(keys)
                                self.auth_active_input = keys[idx]
                        elif event.key == pygame.K_RETURN:
                            self._try_login()
                        else:
                            self._handle_standard_text_input(event)
                                    
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        e_pos = event.pos
                        clicked_input = False
                        for key, rect in self.auth_rects.items():
                            if rect.collidepoint(e_pos):
                                self.auth_active_input = key
                                clicked_input = True
                                break
                        if not clicked_input:
                            self.auth_active_input = None
                        
                        if self.save_check_rect.collidepoint(e_pos):
                            self.save_session_checked = not self.save_session_checked
                        elif self.auth_connect_rect.collidepoint(e_pos):
                            self._try_login()
                        elif self.auth_replay_btn_rect.collidepoint(e_pos):
                            self.app_state = "REPLAY"
                            self.show_replay_menu = True
                        elif self.auth_sessions_btn_rect.collidepoint(e_pos):
                            self.show_session_manager = True
                        elif self.auth_folder_btn_rect.collidepoint(e_pos):
                            self._open_recordings_folder()

                # --- LIVE / REPLAY EVENTS ---
                else:
                    if event.type == pygame.MOUSEWHEEL:
                        if self.show_scoreboard:
                            self.scoreboard_scroll_offset -= event.y * 70
                            ms = getattr(self, 'scoreboard_max_scroll', 8000)
                            self.scoreboard_scroll_offset = max(0, min(ms, self.scoreboard_scroll_offset))
                        else:
                            old_zoom = self.zoom
                            new_zoom = max(0.5, min(10.0, self.zoom + event.y * 0.1 * self.zoom))
                            
                            if new_zoom != old_zoom:
                                mx, my = mouse_pos
                                cx, cy = self.screen_size[0] / 2, self.screen_size[1] / 2
                                factor = (1.0 / new_zoom) - (1.0 / old_zoom)
                                self.pan_offset[0] += (mx - cx) * factor
                                self.pan_offset[1] += (my - cy) * factor
                                
                            self.zoom = new_zoom

                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        handled = False
                        
                        # A. Other Overlays (Search, Scoreboard, Replay Menu)
                        if self.show_player_search:
                            e_pos = event.pos
                            if self.search_panel_rect.collidepoint(e_pos):
                                handled = True
                                if self.search_input_rect.collidepoint(e_pos):
                                    self.search_active = True
                                elif self.search_result_rects:
                                    for p_id, (row, btn) in self.search_result_rects.items():
                                        if btn.collidepoint(e_pos):
                                            self.selected_player_id = p_id
                                            self.show_player_search = self.search_active = False ; break
                                else: self.search_active = False

                        if not handled and self.show_replay_menu:
                            e_pos = event.pos
                            if self.replay_menu_close_rect.collidepoint(e_pos):
                                self.show_replay_menu = False
                                handled = True
                            elif self.replay_folder_btn_rect.collidepoint(e_pos):
                                self._open_recordings_folder()
                                handled = True
                            elif self.replay_play_buttons:
                                for idx, (rect, filename) in self.replay_play_buttons.items():
                                    if rect.collidepoint(e_pos):
                                        if self.replayer.load_recording(filename):
                                            self.app_state = "REPLAY"
                                            self.show_replay_menu = False
                                        handled = True; break

                        if not handled and self.show_scoreboard:
                             e_pos = event.pos
                             pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_ARROW)
                             if self.close_stats_rect.collidepoint(e_pos):
                                 self.show_scoreboard = False
                                 handled = True
                             elif self.scoreboard_player_rects:
                                 for p_id, rect in self.scoreboard_player_rects.items():
                                     if rect.collidepoint(e_pos):
                                         self.selected_player_id = p_id
                                         self.show_scoreboard = False
                                         handled = True; break

                        # B. Main UI Buttons
                        if not handled:
                            if hasattr(self, 'center_button_rect') and self.center_button_rect.collidepoint(mouse_pos):
                                self.zoom = 1.0; self.pan_offset = [0, 0]; self.selected_player_id = None
                                handled = True
                            elif hasattr(self, 'stats_button_rect') and self.stats_button_rect.collidepoint(mouse_pos):
                                self.show_scoreboard = not self.show_scoreboard; handled = True
                            elif hasattr(self, 'spawns_toggle_rect') and self.spawns_toggle_rect.collidepoint(mouse_pos):
                                self.show_spawns = not self.show_spawns; handled = True
                            elif hasattr(self, 'vehicles_toggle_rect') and self.vehicles_toggle_rect.collidepoint(mouse_pos):
                                self.show_vehicles = not self.show_vehicles; handled = True
                            elif hasattr(self, 'search_button_rect') and self.search_button_rect.collidepoint(mouse_pos):
                                self.show_player_search = not self.show_player_search; handled = True
                            elif hasattr(self, 'hide_ui_button_rect') and self.hide_ui_button_rect.collidepoint(mouse_pos):
                                self.show_interface = False; handled = True
                            elif hasattr(self, 'sessions_btn_rect') and self.sessions_btn_rect.collidepoint(mouse_pos):
                                self.show_session_manager = not self.show_session_manager; handled = True
                            elif hasattr(self, 'logout_btn_rect') and self.logout_btn_rect.collidepoint(mouse_pos):
                                self._disconnect(); handled = True

                        # C. App Mode Specific
                        if not handled:
                            if self.app_state == "LIVE":
                                if hasattr(self, 'record_btn_rect') and self.record_btn_rect.collidepoint(mouse_pos):
                                    if self.recorder.is_recording: self.recorder.stop_recording()
                                    else: self.recorder.start_recording(self.session_info.map_name if self.session_info else "unknown")
                                    handled = True
                                elif hasattr(self, 'replays_btn_rect') and self.replays_btn_rect.collidepoint(mouse_pos):
                                    self.show_replay_menu = not self.show_replay_menu; handled = True
                            elif self.app_state == "REPLAY":
                                if hasattr(self, 'live_btn_rect') and self.live_btn_rect.collidepoint(mouse_pos):
                                    self.app_state = "LIVE"; self.replayer.pause(); handled = True
                                elif hasattr(self, 'play_pause_rect') and self.play_pause_rect.collidepoint(mouse_pos):
                                    self.replayer.toggle_pause(); handled = True
                                elif hasattr(self, 'rewind_rect') and self.rewind_rect.collidepoint(mouse_pos):
                                    self.replayer.seek_delta(-10.0); handled = True
                                elif hasattr(self, 'forward_rect') and self.forward_rect.collidepoint(mouse_pos):
                                    self.replayer.seek_delta(10.0); handled = True
                                elif hasattr(self, 'replay_bar_rect') and self.replay_bar_rect.collidepoint(mouse_pos):
                                    self.is_scrubbing = True; self.was_playing_before_scrub = self.replayer.is_playing
                                    self.replayer.pause()
                                    rel_x = mouse_pos[0] - self.replay_bar_rect.x
                                    self.replayer.seek_progress(max(0.0, min(1.0, rel_x / self.replay_bar_rect.width)))
                                    handled = True

                        # D. Map Interaction
                        if not handled and not self.show_scoreboard:
                            if self.map_image:
                                img_rect = self.map_image.get_rect()
                                base_scale = min(self.screen_size[0] / img_rect.width, self.screen_size[1] / img_rect.height)
                                dw, dh = int(img_rect.width * base_scale * self.zoom), int(img_rect.height * base_scale * self.zoom)
                                ox = (self.screen_size[0] - dw) // 2 + int(self.pan_offset[0] * self.zoom)
                                oy = (self.screen_size[1] - dh) // 2 + int(self.pan_offset[1] * self.zoom)
                                
                                # Check vehicles first (they're larger targets)
                                if self.show_vehicles and hasattr(self, 'detected_vehicles'):
                                    for v in self.detected_vehicles:
                                        nx, ny = self._world_to_pixel(v['pos'][0], v['pos'][1])
                                        vx = ox + int(nx * dw)
                                        vy = oy + int(ny * dh)
                                        # Vehicle hitbox (16px radius circle)
                                        if (vx - mouse_pos[0])**2 + (vy - mouse_pos[1])**2 <= 16**2:
                                            # Select first crew member
                                            if v['players']:
                                                self.selected_player_id = v['players'][0].id
                                                handled = True
                                                break
                                
                                # Check players
                                if not handled:
                                    for p_id, data in self.interpolation_data.items():
                                        if 'display_pos' not in data: continue
                                        nx, ny = self._world_to_pixel(data['display_pos'][0], data['display_pos'][1])
                                        if pygame.Rect(ox + int(nx*dw)-15, oy + int(ny*dh)-15, 30, 30).collidepoint(mouse_pos):
                                            self.selected_player_id = p_id; handled = True; break
                                            
                                if not handled:
                                    self.is_dragging = True; self.drag_start_pos = mouse_pos
                                    self.drag_start_pan = list(self.pan_offset)
                                    self.selected_player_id = None # Click map to deselect
                                    handled = True

                    elif event.type == pygame.MOUSEBUTTONUP:
                        if event.button == 1:
                            self.is_dragging = False
                            if hasattr(self, 'is_scrubbing') and self.is_scrubbing:
                                self.is_scrubbing = False
                                if hasattr(self, 'was_playing_before_scrub') and self.was_playing_before_scrub:
                                    self.replayer.play()
                    elif event.type == pygame.MOUSEMOTION:
                        if hasattr(self, 'is_scrubbing') and self.is_scrubbing:
                            if hasattr(self, 'replay_bar_rect'):
                                rel_x = mouse_pos[0] - self.replay_bar_rect.x
                                progress = max(0.0, min(1.0, rel_x / self.replay_bar_rect.width))
                                self.replayer.seek_progress(progress)
                        elif self.is_dragging:
                            dx = (mouse_pos[0] - self.drag_start_pos[0]) / self.zoom
                            dy = (mouse_pos[1] - self.drag_start_pos[1]) / self.zoom
                            self.pan_offset[0] = self.drag_start_pan[0] + dx
                            self.pan_offset[1] = self.drag_start_pan[1] + dy
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_TAB:
                            self.show_scoreboard = not self.show_scoreboard
                            pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_ARROW)
                        elif event.key == pygame.K_h:
                            self.show_interface = not self.show_interface
                        
                        elif self.search_active:
                            if event.key == pygame.K_BACKSPACE:
                                self.search_query = self.search_query[:-1]
                            elif event.key == pygame.K_ESCAPE:
                                self.search_active = False
                                self.show_player_search = False
                                self.search_query = ""
                            elif event.key == pygame.K_RETURN:
                                if self.search_results:
                                    self.selected_player_id = self.search_results[0].id
                                    self.show_player_search = False
                                    self.search_active = False
                                    self.search_query = ""
                            elif event.unicode and len(event.unicode) == 1:
                                if len(self.search_query) < 50:
                                    self.search_query += event.unicode


            self.screen.fill((20, 20, 20))
            
            if self.app_state == "AUTH":
                self._draw_auth_screen(mouse_pos)
            else:
                if self.app_state == "REPLAY":
                    self.current_data_timestamp = self.replayer.get_sim_time()
                    self._sync_replay_state()
                else:
                    self.current_data_timestamp = time.time()
                
                now = self.current_data_timestamp
                self._draw_map_and_ui(mouse_pos, now)

            self._update_cursor(mouse_pos)

            pygame.display.flip()
            self.clock.tick(60)
        
        pygame.quit()
        os._exit(0)

    def _draw_map_and_ui(self, mouse_pos, now):
        # --- DATA SNAPSHOT (Minimize lock time) ---
        with self.lock:
            active_session = self.session_info
            interp_snapshot = self.interpolation_data.copy()
            players_snapshot = list(self.players)
            active_axis_is_start = self._axis_is_start

        hovered_player = None # Initialize for the whole frame

        if active_session:
            pretty_name = resolve_map_data(active_session.map_name).pretty_name
            pygame.display.set_caption(f"{active_session.server_name} || {pretty_name} || {active_session.team_axis_score}:{active_session.team_allied_score}")

        if self.map_image:
            img_rect = self.map_image.get_rect()
            base_scale = min(self.screen_size[0] / img_rect.width, self.screen_size[1] / img_rect.height)
            draw_w = int(img_rect.width * base_scale * self.zoom)
            draw_h = int(img_rect.height * base_scale * self.zoom)
            offset_x = (self.screen_size[0] - draw_w) // 2 + int(self.pan_offset[0] * self.zoom)
            offset_y = (self.screen_size[1] - draw_h) // 2 + int(self.pan_offset[1] * self.zoom)
            draw_area = (offset_x, offset_y, draw_w, draw_h)

            # Viewport Clipping
            screen_rect = pygame.Rect(0, 0, self.screen_size[0], self.screen_size[1])
            map_rect = pygame.Rect(offset_x, offset_y, draw_w, draw_h)
            visible_rect = screen_rect.clip(map_rect)
            
            if visible_rect.width > 0 and visible_rect.height > 0:
                rel_x = visible_rect.x - offset_x
                rel_y = visible_rect.y - offset_y
                total_scale = base_scale * self.zoom
                source_x = int(rel_x / total_scale)
                source_y = int(rel_y / total_scale)
                source_w = int(visible_rect.width / total_scale) + 1
                source_h = int(visible_rect.height / total_scale) + 1
                source_rect = pygame.Rect(source_x, source_y, source_w, source_h)
                source_rect = source_rect.clip(img_rect)
                
                if source_rect.width > 0 and source_rect.height > 0:
                    bg_key = (tuple(source_rect), visible_rect.size, self.zoom)
                    if self._map_bg_cache is None or self._map_bg_key != bg_key:
                        try:
                            chunk = self.map_image.subsurface(source_rect)
                            
                            # PERFORMANCE OPTIMIZATION: 
                            # Avoid smoothscale during movement (pan, auto-center)
                            is_camera_moving = self.is_dragging or (self.selected_player_id is not None and self.zoom > 1.1)
                            
                            if is_camera_moving:
                                scaled_chunk = pygame.transform.scale(chunk, (visible_rect.width, visible_rect.height))
                            else:
                                scaled_chunk = pygame.transform.smoothscale(chunk, (visible_rect.width, visible_rect.height))
                            
                            self._map_bg_cache = scaled_chunk
                            self._map_bg_key = bg_key
                        except Exception as e:
                            logger.error(f"Failed to create map subsurface: {e} | SourceRect: {source_rect} | VisibleRect: {visible_rect}")
                
                if self._map_bg_cache:
                    self.screen.blit(self._map_bg_cache, visible_rect.topleft)

                # --- RE-USE OR CREATE OVERLAY SURFACES ---
                if self._overlay_surface is None or self.screen_size != self._last_screen_size:
                    self._overlay_surface = pygame.Surface(self.screen_size, pygame.SRCALPHA)
                    self._grid_surface = pygame.Surface(self.screen_size, pygame.SRCALPHA)
                    self._last_screen_size = list(self.screen_size)
                
                self._overlay_surface.fill((0, 0, 0, 0))
                self._grid_surface.fill((0, 0, 0, 0))

                if active_session:
                    allies_overlay = (60, 80, 140, 80)
                    axis_overlay = (140, 60, 60, 80)
                    allied_score = active_session.team_allied_score
                    axis_score = active_session.team_axis_score
                    
                    axis_is_start = active_axis_is_start
                    map_data = resolve_map_data(active_session.map_name)
                    is_vertical = map_data.orientation == Orientation.VERTICAL
                    
                    # Debug logging (throttled)
                    if not hasattr(self, '_last_zone_log') or time.time() - self._last_zone_log > 5.0:
                        logger.info(f"[ZONE DEBUG] Map: {active_session.map_name} | Axis: {axis_score}, Allies: {allied_score} | AxisIsStart: {axis_is_start}")
                        self._last_zone_log = time.time()

                    if axis_is_start is not None:
                        GRID_SIZE = 5
                        GRID_TOTAL = 10
                        
                        if is_vertical:
                            col_start, col_end = 2, 8
                            col_width = draw_w / GRID_TOTAL
                            row_height = draw_h / GRID_SIZE
                            for row in range(GRID_SIZE):
                                for col in range(col_start, col_end):
                                    x = offset_x + int(col * col_width)
                                    y = offset_y + int(row * row_height)
                                    w = int(col_width)
                                    h = int(row_height)
                                    # Clipping check for rects
                                    if x + w < 0 or x > self.screen_size[0] or y + h < 0 or y > self.screen_size[1]:
                                        continue
                                    if axis_is_start:
                                        if row < axis_score: pygame.draw.rect(self._overlay_surface, axis_overlay, (x, y, w, h))
                                        elif row >= (GRID_SIZE - allied_score): pygame.draw.rect(self._overlay_surface, allies_overlay, (x, y, w, h))
                                    else:
                                        if row < allied_score: pygame.draw.rect(self._overlay_surface, allies_overlay, (x, y, w, h))
                                        elif row >= (GRID_SIZE - axis_score): pygame.draw.rect(self._overlay_surface, axis_overlay, (x, y, w, h))
                        else:
                            row_start, row_end = 2, 8
                            col_width = draw_w / GRID_SIZE
                            row_height = draw_h / GRID_TOTAL
                            for col in range(GRID_SIZE):
                                for row in range(row_start, row_end):
                                    x = offset_x + int(col * col_width)
                                    y = offset_y + int(row * row_height)
                                    w = int(col_width)
                                    h = int(row_height)
                                    # Clipping check for rects
                                    if x + w < 0 or x > self.screen_size[0] or y + h < 0 or y > self.screen_size[1]:
                                        continue
                                    if axis_is_start:
                                        if col < axis_score: pygame.draw.rect(self._overlay_surface, axis_overlay, (x, y, w, h))
                                        elif col >= (GRID_SIZE - allied_score): pygame.draw.rect(self._overlay_surface, allies_overlay, (x, y, w, h))
                                    else:
                                        if col < allied_score: pygame.draw.rect(self._overlay_surface, allies_overlay, (x, y, w, h))
                                        elif col >= (GRID_SIZE - axis_score): pygame.draw.rect(self._overlay_surface, axis_overlay, (x, y, w, h))

                        self.screen.blit(self._overlay_surface, (0, 0))

                    else:
                        if not hasattr(self, '_logged_no_session'):
                            logger.warning("Zone filling: No session_info available")
                            self._logged_no_session = True

                # --- Coordinate Grid Drawing ---
                self._draw_coordinate_grid(draw_area, active_session)

                # --- Spawns and Vehicles ---
                if self.show_spawns:
                    self._draw_spawns(draw_area)
                if self.show_vehicles:
                    self._draw_vehicles(draw_area)



            # Draw Players
            # Filter out players that are in vehicles
            vehicle_hidden_ids = getattr(self, 'vehicle_player_ids', set())

            sorted_players_to_draw = []
            for p_id, data in self.interpolation_data.items():
                if 'display_pos' not in data: continue
                if 'player' not in data: continue 
                player = data['player']
                
                if str(player.id) in vehicle_hidden_ids:
                    continue
                
                # Update interpolation for smooth movement
                elapsed = now - data['start_time']
                interp_dur = data.get('duration', (0.3 if self.app_state == "REPLAY" else 1.2))
                t = max(0.0, min(1.0, elapsed / interp_dur))
                curr_x = data['start_pos'][0] + (data['target_pos'][0] - data['start_pos'][0]) * t
                curr_y = data['start_pos'][1] + (data['target_pos'][1] - data['start_pos'][1]) * t
                data['display_pos'] = (curr_x, curr_y)
                    
                sorted_players_to_draw.append((p_id, data))

            # Sort by Y for simple depth
            sorted_players_to_draw.sort(key=lambda x: x[1]['display_pos'][1])

            for p_id, data in sorted_players_to_draw:
                px, py = self._world_to_pixel(data['display_pos'][0], data['display_pos'][1])
                screen_x = draw_area[0] + int(px * draw_area[2])
                screen_y = draw_area[1] + int(py * draw_area[3])
                
                # Clipping
                if screen_x < -20 or screen_x > self.screen_size[0] + 20 or screen_y < -20 or screen_y > self.screen_size[1] + 20:
                    continue
                    
                player = data['player']
                team = player.team.lower()
                role_id = player.role_id
                
                # Update hovered player
                if hovered_player is None:
                    # Simple Distance check (approx 15px radius)
                    if (screen_x - mouse_pos[0])**2 + (screen_y - mouse_pos[1])**2 < 225:
                        hovered_player = player
                
                # Get team color
                color = self.team_colors.get(team, self.default_color)
                
                # Selected highlight - Pulsating halo
                if self.selected_player_id == p_id:
                    pulse = (math.sin(time.time() * 8) + 1) / 2
                    radius = 12 + pulse * 5
                    alpha = 150 + int(pulse * 105)
                    
                    # Outer pulsating ring
                    if not hasattr(self, '_highlight_surface'):
                        self._highlight_surface = pygame.Surface((50, 50), pygame.SRCALPHA)
                    
                    self._highlight_surface.fill((0, 0, 0, 0))
                    center = 25
                    pygame.draw.circle(self._highlight_surface, (255, 255, 255, alpha), (center, center), int(radius), 2)
                    self.screen.blit(self._highlight_surface, (screen_x - center, screen_y - center))
                    
                    # Inner solid ring
                    pygame.draw.circle(self.screen, (255, 255, 255), (screen_x, screen_y), 11, 1)
                    
                    # Lighten color for selected player
                    color = tuple(min(255, c + 60) for c in color)
                
                # Draw background circles (team color)
                pygame.draw.circle(self.screen, (30, 30, 30), (screen_x, screen_y), 11)
                pygame.draw.circle(self.screen, color, (screen_x, screen_y), 9)
                
                # Icon
                icon_btn = None
                rk = ROLE_ID_KEY_MAP.get(role_id)
                if rk:
                    icon_btn = self.role_icons.get(rk)
                if not icon_btn:
                    # Fallback to loadout
                    loadout_lower = str(player.role).lower()
                    for key, role_name in self.loadout_to_role.items():
                        if key in loadout_lower:
                            icon_btn = self.role_icons.get(role_name)
                            break
                
                if icon_btn:
                    icon_scaled = self._get_scaled_icon(icon_btn, 14)
                    icon_tinted = self._get_tinted_icon(icon_scaled, (255, 255, 255))
                    self.screen.blit(icon_tinted, (screen_x - 7, screen_y - 7))

                

                # Hover highlight
                if hovered_player == player:
                    pygame.draw.circle(self.screen, (255, 255, 255), (screen_x, screen_y), 14, 2)
                
                # Name with alpha transparency
                # Default: Slightly visible (160)
                # If someone is selected:
                #   - Selected player: Brightest (255)
                #   - Others: Dimmed (60)
                name_alpha = 200
                if self.selected_player_id:
                    if player.id == self.selected_player_id:
                        name_alpha = 255
                    else:
                        name_alpha = 60
                
                name_surf = self.name_font.render(player.name, True, (255, 255, 255))
                name_surf.set_alpha(name_alpha)
                self.screen.blit(name_surf, (screen_x - (name_surf.get_width() // 2), screen_y - 22))


            # Draw Bullet Tracers
            bullets_to_keep = []
            for b in self.active_bullets:
                t = (now - b['start_time']) / b['duration']
                if t < 1.0:
                    bullets_to_keep.append(b)
                    start_pos = b['start_world']
                    end_pos = b['end_world']
                    
                    sx, sy = self._world_to_pixel(start_pos[0], start_pos[1])
                    ex, ey = self._world_to_pixel(end_pos[0], end_pos[1])
                    
                    px_start = (draw_area[0] + int(sx * draw_area[2]), draw_area[1] + int(sy * draw_area[3]))
                    px_end = (draw_area[0] + int(ex * draw_area[2]), draw_area[1] + int(ey * draw_area[3]))
                    
                    # Draw bullet path (faint line)
                    alpha = max(0, min(255, int(255 * (1.0 - t))))
                    
                    # Use screen directly if possible for lines, or a single reused overlay
                    # Pygame 2 handles line drawing reasonably well
                    if not hasattr(self, '_bullet_overlay'):
                        self._bullet_overlay = pygame.Surface(self.screen_size, pygame.SRCALPHA)
                    
                    # We use the overlay for alpha lines if they are many, 
                    # but for few bullets, direct screen with small surfaces is okay.
                    # However, creating surfaces in a loop is bad.
                    pygame.draw.line(self.screen, (255, 200, 50, alpha), px_start, px_end, 2)
            self.active_bullets = bullets_to_keep

            # Draw dying players
            deaths_to_keep = {}
            for d_id, d in list(self.dying_players.items()):
                t = (now - d['death_time']) / d['duration']
                if t < 1.0:
                    nx, ny = self._world_to_pixel(d['world_pos'][0], d['world_pos'][1])
                    px = draw_area[0] + int(nx * draw_area[2])
                    py = draw_area[1] + int(ny * draw_area[3])
                    alpha = max(0, min(255, int(255 * (1.0 - t))))
                    dark_color = [max(0, min(255, int(c * 0.2))) for c in d['color']]
                    
                    # Use pre-rendered circle or draw directly if possible
                    # Draw death markers
                    # Use a small surface for alpha circles if needed, but for now let's try 
                    # to draw with clamped colors. If the screen doesn't support alpha in draw, 
                    # we might need a different approach.
                    if alpha >= 255:
                        pygame.draw.circle(self.screen, (0, 0, 0), (px, py), 11)
                        pygame.draw.circle(self.screen, tuple(dark_color), (px, py), 9)
                    else:
                        # Draw onto a small temporary surface for alpha blending
                        circ_surf = pygame.Surface((24, 24), pygame.SRCALPHA)
                        pygame.draw.circle(circ_surf, (0, 0, 0, alpha), (12, 12), 11)
                        pygame.draw.circle(circ_surf, (*dark_color, alpha), (12, 12), 9)
                        self.screen.blit(circ_surf, (px - 12, py - 12))
                    # Icon Resolution (Mirroring Live Player Logic)
                    icon_btn = None
                    role_key = ROLE_ID_KEY_MAP.get(d.get('role_id'))
                    if role_key: 
                        icon_btn = self.role_icons.get(role_key)
                    if not icon_btn:
                        # Try generic loadout fallback
                        loadout_lower = str(d.get('role', '')).lower()
                        # Use stored loadout if available as it's more precise usually? 
                        # Actually p.role often contains the loadout name in this codebase context
                        if d.get('loadout'): loadout_lower = str(d.get('loadout')).lower()
                        
                        for key, role_name in self.loadout_to_role.items():
                            if key in loadout_lower:
                                icon_btn = self.role_icons.get(role_name)
                                break
                    
                    # Draw Icon if found
                    if icon_btn:
                        icon_scaled = self._get_scaled_icon(icon_btn, 14)
                        # Tint to white/grey for death
                        icon_tinted = self._get_tinted_icon(icon_scaled, (200, 200, 200)) 
                        icon_tinted.set_alpha(alpha)
                        self.screen.blit(icon_tinted, (px - 7, py - 7))

                    n_alpha = max(0, min(255, int(210 * (1.0 - t)))) 
                    death_name = self.name_font.render(d.get('name', ''), True, (255, 255, 255))
                    death_name.set_alpha(n_alpha)
                    self.screen.blit(death_name, (px - (death_name.get_width() // 2), py - 24))
                    deaths_to_keep[d_id] = d
            self.dying_players = deaths_to_keep

            # (Duplicate Loop Removed)

            # Draw Kill Feed
            if self.show_interface:
                self._draw_kill_feed()
                self._draw_chat()

        # --- OVERLAYS (Drawn over everything) ---
        if self.show_scoreboard:
            if self.show_interface:
                self._draw_scoreboard(players_snapshot)
        else:
            if self.app_state != "AUTH" or self.show_session_manager:
                if self.app_state in ("LIVE", "REPLAY"):
                    if self.show_interface:
                        self._draw_ui_controls(mouse_pos)
                    if self.selected_player_id and self.show_interface:
                        selected_player = next((p for p in players_snapshot if p.id == self.selected_player_id), None)
                        if selected_player: self._draw_player_card(selected_player)

        if hovered_player and not self.show_scoreboard:
            if self.show_interface:
                self._draw_tooltip(mouse_pos, hovered_player)

        if self.show_interface:
            self._draw_top_hud(active_session)

        if self.show_replay_menu:
            if self.show_interface:
                self._draw_replay_menu()
        
        if self.show_player_search:
            if self.show_interface:
                self._draw_player_search(mouse_pos)
        
        if self.show_session_manager:
            if self.show_interface:
                self._draw_session_manager(mouse_pos)
        # Auto-centering logic
        self._handle_auto_centering(active_session)

        # Draw UI Notification (Toast)
        if self.ui_notification and time.time() - self.ui_notification_time < 3.0:
            msg_surf = self.bold_font.render(self.ui_notification, True, (255, 255, 255))
            pad = 15
            msg_w, msg_h = msg_surf.get_width() + pad*2, msg_surf.get_height() + pad*2
            msg_rect = pygame.Rect((self.screen_size[0] - msg_w)//2, self.screen_size[1] - msg_h - 40, msg_w, msg_h)
            
            # Background with fade out
            alpha = 255
            age = time.time() - self.ui_notification_time
            if age > 2.0: alpha = int(255 * (1.0 - (age - 2.0)))
            
            s = pygame.Surface((msg_w, msg_h), pygame.SRCALPHA)
            pygame.draw.rect(s, (40, 180, 100, alpha), (0, 0, msg_w, msg_h), border_radius=8)
            s.blit(msg_surf, (pad, pad))
            self.screen.blit(s, msg_rect)

    def _handle_auto_centering(self, active_session):
        """Center the map on the selected player if zoom is high enough."""
        if not self.selected_player_id or self.zoom <= 1.1 or self.is_dragging or not self.map_image:
            return

        data = self.interpolation_data.get(self.selected_player_id)
        if not data or 'display_pos' not in data:
            return

        img_rect = self.map_image.get_rect()
        base_scale = min(self.screen_size[0] / img_rect.width, self.screen_size[1] / img_rect.height)
        draw_w = int(img_rect.width * base_scale * self.zoom)
        draw_h = int(img_rect.height * base_scale * self.zoom)

        target_x, target_y = data['display_pos']
        nx = (target_x + 100000) / 200000
        ny = (target_y + 100000) / 200000
        
        # Calculate pan_offset to make target_x, target_y at screen center
        desired_pan_x = (self.screen_size[0]/2 - (self.screen_size[0] - draw_w)//2 - nx * draw_w) / self.zoom
        desired_pan_y = (self.screen_size[1]/2 - (self.screen_size[1] - draw_h)//2 - ny * draw_h) / self.zoom
        
        # Smooth interpolation
        self.pan_offset[0] += (desired_pan_x - self.pan_offset[0]) * 0.05
        self.pan_offset[1] += (desired_pan_y - self.pan_offset[1]) * 0.05

    def _draw_coordinate_grid(self, draw_area, active_session):
        offset_x, offset_y, draw_w, draw_h = draw_area
        
        map_data = None
        if active_session:
            map_data = resolve_map_data(active_session.map_name)
        
        is_vertical = map_data and map_data.orientation == Orientation.VERTICAL
        if is_vertical:
            g_x_start, g_x_end = 2, 8
            g_y_start, g_y_end = 0, 10
        else:
            g_x_start, g_x_end = 0, 10
            g_y_start, g_y_end = 2, 8

        grid_color = (255, 255, 255, 180) 
        
        # Main Grid Lines
        for i in range(g_x_start, g_x_end + 1):
            lx = offset_x + i * draw_w / 10.0
            if lx >= offset_x and lx <= offset_x + draw_w:
                top_y = offset_y + g_y_start * draw_h / 10.0
                bot_y = offset_y + g_y_end * draw_h / 10.0
                pygame.draw.line(self.screen, grid_color, (int(lx), int(max(offset_y, top_y))), (int(lx), int(min(offset_y + draw_h, bot_y))), 3)

        for i in range(g_y_start, g_y_end + 1):
            ly = offset_y + i * draw_h / 10.0
            if ly >= offset_y and ly <= offset_y + draw_h:
                left_x = offset_x + g_x_start * draw_w / 10.0
                right_x = offset_x + g_x_end * draw_w / 10.0
                pygame.draw.line(self.screen, grid_color, (int(max(offset_x, left_x)), int(ly)), (int(min(offset_x + draw_w, right_x)), int(ly)), 3)

        # Sub-grids
        sub_grid_color = (255, 255, 255, 100)
        for i in range(g_x_start, g_x_end):
            for j in range(g_y_start, g_y_end):
                x_base = offset_x + i * draw_w / 10.0
                y_base = offset_y + j * draw_h / 10.0
                w_sector = draw_w / 10.0
                h_sector = draw_h / 10.0
                
                # Clipping: Skip if entirely outside
                if x_base + w_sector < 0 or x_base > self.screen_size[0] or y_base + h_sector < 0 or y_base > self.screen_size[1]:
                    continue
                
                for k in range(1, 3):
                    sub_lx = x_base + k * w_sector / 3.0
                    pygame.draw.line(self._grid_surface, sub_grid_color, (int(sub_lx), int(y_base)), (int(sub_lx), int(y_base + h_sector)), 1)
                    sub_ly = y_base + k * h_sector / 3.0
                    pygame.draw.line(self._grid_surface, sub_grid_color, (int(x_base), int(sub_ly)), (int(x_base + w_sector), int(sub_ly)), 1)
                
                # Labels
                if self.zoom >= 0.7:
                    label = f"{chr(65 + i)}{j + 1}"
                    shadow = self.bold_font.render(label, True, (0, 0, 0))
                    txt = self.bold_font.render(label, True, (255, 255, 255))
                    self.screen.blit(shadow, (int(x_base + 6), int(y_base + 6)))
                    self.screen.blit(txt, (int(x_base + 5), int(y_base + 5)))

        self.screen.blit(self._grid_surface, (0, 0))

    def _draw_spawns(self, draw_area):
        spawns = self.spawn_tracker.get_spawns()
        for s in spawns:
            nx, ny = self._world_to_pixel(s.x, s.y)
            px = draw_area[0] + int(nx * draw_area[2])
            py = draw_area[1] + int(ny * draw_area[3])
            
            if px < 0 or px > self.screen_size[0] or py < 0 or py > self.screen_size[1]:
                continue
            
            icon = self.spawn_icons.get(s.spawn_type.value)
            if icon:
                # Tint by team
                color = self.team_colors.get(s.team.lower(), self.default_color)
                # Spawns are usually slightly larger than players
                scaled = self._get_scaled_icon(icon, 24)
                tinted = self._get_tinted_icon(scaled, color)
                
                # Draw icon first
                self.screen.blit(tinted, (px - 12, py - 12))
                
                # Black outline circle AFTER icon (so it's on top)
                pygame.draw.circle(self.screen, (0, 0, 0), (px, py), 13, 2)
                
                # Label for units
                if s.spawn_type == SpawnType.OUTPOST and s.unit:
                    label = self.name_font.render(s.unit, True, (255, 255, 255))
                    self.screen.blit(label, (px - label.get_width() // 2, py + 14))

    def _draw_vehicles(self, draw_area):
        mouse_pos = pygame.mouse.get_pos()
        hovered_vehicle_players = []
        
        for v in self.detected_vehicles:
            nx, ny = self._world_to_pixel(v['pos'][0], v['pos'][1])
            px = draw_area[0] + int(nx * draw_area[2])
            py = draw_area[1] + int(ny * draw_area[3])
            
            if px < 0 or px > self.screen_size[0] or py < 0 or py > self.screen_size[1]:
                continue
            
            # Draw vehicle icon based on detected type
            icon_key = v.get('icon_key', 'armor')
            icon = self.role_icons.get(icon_key.lower()) or self.role_icons.get("armor")
            
            if icon:
                color = self.team_colors.get(v['team'].lower(), self.default_color)
                
                # Hover detection
                # Vehicle Hitbox (Circle ~16px)
                is_hover = (px - mouse_pos[0])**2 + (py - mouse_pos[1])**2 <= 16**2
                
                if is_hover:
                    hovered_vehicle_players = v['players']
                    
                # Circle background for vehicle
                pygame.draw.circle(self.screen, (20, 20, 20), (px, py), 16)
                pygame.draw.circle(self.screen, (255, 255, 255) if is_hover else color, (px, py), 14, 2)
                
                scaled = self._get_scaled_icon(icon, 18)
                tinted = self._get_tinted_icon(scaled, (255, 255, 255))
                self.screen.blit(tinted, (px - 9, py - 9))
                
                # Squad Label
                label = self.name_font.render(v['unit'], True, (255, 255, 255))
                self.screen.blit(label, (px - label.get_width() // 2, py - 30))
        
        # Draw tooltips for all crew members if hovered
        if hovered_vehicle_players:
             self._draw_vehicle_crew_tooltip(mouse_pos, hovered_vehicle_players)

    def _draw_vehicle_crew_tooltip(self, pos, players):
        """Draw horizontal row of crew tooltips."""
        # Offset to not cover the vehicle
        start_x, start_y = pos[0] + 20, pos[1] + 20
        
        # Horizontal layout with spacing
        for i, p in enumerate(players):
            # 300px spacing to prevent overlap (tooltips can be ~280px wide)
            self._draw_tooltip((start_x + i * 300, start_y), p)


    def _draw_top_hud(self, session_override=None):
        """Draw the permanent top HUD with scores and map info."""
        session = session_override if session_override is not None else self.session_info
        if not session:
            return

        # 1. Resolve Map Data
        map_data = resolve_map_data(session.map_name)
        pretty_name = map_data.pretty_name

        # 2. Determine Factions
        if map_data.id != UNKNOWN_MAP_NAME:
            axis_icon_name = map_data.axis.name
            allied_icon_name = map_data.allies.name
        else:
            # Fallback for unknown maps
            factions = {0: "Germany", 1: "US", 2: "Soviet", 3: "UK", 8: "8th Army", 10: "DAK"}
            axis_icon_name = factions.get(session.axis_faction, "Germany")
            allied_icon_name = factions.get(session.allied_faction, "US")

        # Icons
        axis_icon = self.team_icons.get(axis_icon_name)
        allied_icon = self.team_icons.get(allied_icon_name)
        
        # Render Text
        score_text = f"{session.team_axis_score}  -  {session.team_allied_score}"
        ssur = self.bold_font.render(score_text, True, (255, 255, 255))
        
        # Match Time
        time_text = getattr(session, 'match_time', "0:00:00")
        time_sur = self.name_font.render(time_text, True, (200, 200, 200))
        
        # Calculate Total Content Width dynamically for perfect centering
        ICON_W = 28
        GAP = 15
        PADDING_X = 20
        
        # [Icon] GAP [Score] GAP [Icon]
        content_w = ICON_W + GAP + ssur.get_width() + GAP + ICON_W
        hud_w = max(content_w, time_sur.get_width() + 20) + PADDING_X * 2
        
        # 3. Drawing Island Background
        hud_h = 60 # Increased height for timer
        start_x = (self.screen_size[0] - hud_w) // 2
        
        if not hasattr(self, '_hud_bg_cache') or self._hud_bg_cache.get_width() != hud_w or self._hud_bg_cache.get_height() != hud_h:
            self._hud_bg_cache = pygame.Surface((hud_w, hud_h), pygame.SRCALPHA)
            pygame.draw.rect(self._hud_bg_cache, (20, 40, 80, 180), self._hud_bg_cache.get_rect(), border_bottom_left_radius=12, border_bottom_right_radius=12)
            pygame.draw.rect(self._hud_bg_cache, (100, 120, 150, 100), self._hud_bg_cache.get_rect(), width=1, border_bottom_left_radius=12, border_bottom_right_radius=12)
        
        self.screen.blit(self._hud_bg_cache, (start_x, 0))
        
        # 4. Drawing Content
        cy = hud_h // 2 - 8 # Shift up slightly for score
        
        self.screen.blit(ssur, (start_x + (hud_w - ssur.get_width())//2, cy - ssur.get_height()//2))
        
        # Draw Time
        self.screen.blit(time_sur, (start_x + (hud_w - time_sur.get_width())//2, cy + 18))
        
        # Draw Icons (Center vertically relative to SCORE, not full hud)
        if axis_icon:
            scaled = self._get_scaled_icon(axis_icon, 28)
            # Left side of score
            ix = start_x + (hud_w - content_w)//2
            self.screen.blit(scaled, (ix, cy - 14))
            
        if allied_icon:
            scaled = self._get_scaled_icon(allied_icon, 28)
            # Right side of score
            ix = start_x + (hud_w + content_w)//2 - 28
            self.screen.blit(scaled, (ix, cy - 14))

        return # End of function override

        # 4. Drawing Content
        curr_x = start_x + PADDING_X
        
        # AXIS Icon
        if axis_icon:
            iscl = pygame.transform.scale(axis_icon, (ICON_W, ICON_W))
            self.screen.blit(iscl, (curr_x, (hud_h - ICON_W) // 2))
        curr_x += ICON_W + GAP
        
        # SCORE
        self.screen.blit(ssur, (curr_x, (hud_h - ssur.get_height()) // 2))
        curr_x += ssur.get_width() + GAP
        
        # ALLIED Icon
        if allied_icon:
            iscl = pygame.transform.scale(allied_icon, (ICON_W, ICON_W))
            self.screen.blit(iscl, (curr_x, (hud_h - ICON_W) // 2))
        

    def _draw_replay_menu(self):
        # Semi-transparent background
        overlay = pygame.Surface(self.screen_size, pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 200))
        self.screen.blit(overlay, (0, 0))
        
        WIDTH = 600
        HEIGHT = 500
        x = (self.screen_size[0] - WIDTH) // 2
        y = (self.screen_size[1] - HEIGHT) // 2
        
        # Menu Background
        pygame.draw.rect(self.screen, (30, 32, 40), (x, y, WIDTH, HEIGHT), border_radius=12)
        pygame.draw.rect(self.screen, (60, 70, 80), (x, y, WIDTH, HEIGHT), 2, border_radius=12)
        
        # Header
        title = self.bold_font.render("Replays", True, (255, 255, 255))
        self.screen.blit(title, (x + 20, y + 20))

        # Folder button next to title
        self.replay_folder_btn_rect = pygame.Rect(x + 130, y + 18, 160, 26)
        fh = self.replay_folder_btn_rect.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(self.screen, (70, 80, 100) if fh else (50, 60, 80), self.replay_folder_btn_rect, border_radius=6)
        ft = self.name_font.render("Open Replays Folder", True, (200, 220, 255))
        self.screen.blit(ft, (self.replay_folder_btn_rect.centerx - ft.get_width()//2, self.replay_folder_btn_rect.centery - ft.get_height()//2))

        # Close Button
        self.replay_menu_close_rect = pygame.Rect(x + WIDTH - 40, y + 20, 20, 20)
        pygame.draw.line(self.screen, (200, 200, 200), (self.replay_menu_close_rect.left, self.replay_menu_close_rect.top), (self.replay_menu_close_rect.right, self.replay_menu_close_rect.bottom), 2)
        pygame.draw.line(self.screen, (200, 200, 200), (self.replay_menu_close_rect.right, self.replay_menu_close_rect.top), (self.replay_menu_close_rect.left, self.replay_menu_close_rect.bottom), 2)
        
        # List files
        files = self.replayer.get_recordings()
        list_y = y + 70
        
        if not files:
            msg = self.font.render("No recordings found", True, (150, 150, 150))
            self.screen.blit(msg, (x + 20, list_y))
        else:
            self.replay_play_buttons = {}
            for i, f in enumerate(files[:10]):
                # File row
                row_rect = pygame.Rect(x + 20, list_y, WIDTH - 40, 35)
                is_hover = row_rect.collidepoint(pygame.mouse.get_pos())
                color = (40, 45, 55) if not is_hover else (50, 60, 70)
                pygame.draw.rect(self.screen, color, row_rect, border_radius=6)
                
                display_name = f
                parts = f.split('_')
                if len(parts) >= 3:
                    # Expecting format: YYYY-MM-DD_HH-MM-SS_mapname.jsonl
                    map_part = parts[-1].replace(".jsonl", "")
                    m_data = resolve_map_data(map_part)
                    
                    if m_data.id != UNKNOWN_MAP_NAME:
                        date_str = f"{parts[0]} {parts[1].replace('-', ':')}"
                        display_name = f"{date_str} - {m_data.pretty_name}"

                f_surf = self.font.render(display_name, True, (220, 220, 220))
                self.screen.blit(f_surf, (x + 30, list_y + 8))
                
                # Play button
                play_btn_rect = pygame.Rect(x + WIDTH - 100, list_y + 5, 70, 25)
                # Store for click handling
                self.replay_play_buttons[i] = (play_btn_rect, f)
                
                btn_color = (40, 120, 60) if play_btn_rect.collidepoint(pygame.mouse.get_pos()) else (30, 90, 50)
                pygame.draw.rect(self.screen, btn_color, play_btn_rect, border_radius=4)
                
                p_txt = self.name_font.render("PLAY", True, (255, 255, 255))
                self.screen.blit(p_txt, (play_btn_rect.centerx - p_txt.get_width()//2, play_btn_rect.centery - p_txt.get_height()//2))
                
                list_y += 40



    def _draw_tooltip(self, pos, player: Player):
        # Configuration
        PADDING = 12
        LINE_SPACING = 5
        BG_COLOR = (25, 25, 30, 240)
        BORDER_COLOR = (70, 70, 80, 255)
        TEXT_WHITE = (255, 255, 255)
        TEXT_GRAY = (190, 190, 190)
        TEXT_YELLOW = (220, 220, 100)
        TEXT_RED = (255, 120, 120)
        TEXT_BLUE = (150, 200, 255)

        # -- Content Preparation --
        
        # Name & Tag
        name_str = player.name
        if player.clantag:
            name_str = f"[{player.clantag}] {player.name}"
        
        # Stats - Full Names
        score_c = f"Combat: {player.combat_score}"
        score_o = f"Offense: {player.offense_score}"
        score_d = f"Defense: {player.defense_score}"
        score_s = f"Support: {player.support_score}"

        # Fonts
        # Header
        s_name = self.bold_font.render(name_str, True, TEXT_WHITE)
        s_lvl = self.name_font.render(f"Lvl {player.level}", True, TEXT_YELLOW)
        
        # Identity
        s_team_unit = self.font.render(f"{player.team} / {player.unit}", True, TEXT_GRAY)
        s_role = self.font.render(f"{player.role}", True, TEXT_WHITE)
        s_loadout = self.name_font.render(f"{player.loadout}", True, TEXT_BLUE)
        
        # K/D
        s_kd = self.bold_font.render(f"Kills: {player.kills}   Deaths: {player.deaths}", True, TEXT_RED)
        
        # Scores
        s_sc_c = self.name_font.render(score_c, True, TEXT_GRAY)
        s_sc_o = self.name_font.render(score_o, True, TEXT_GRAY)
        s_sc_d = self.name_font.render(score_d, True, TEXT_GRAY)
        s_sc_s = self.name_font.render(score_s, True, TEXT_GRAY)
        
        # -- Layout Calculation --
        
        # Calculate Box Width
        # Row 1: Name + gap + Lvl
        w_row1 = s_name.get_width() + 15 + s_lvl.get_width()
        
        # Row Scores: We'll do 2 columns
        # Col 1: Combat, Defense
        # Col 2: Offense, Support
        w_col1 = max(s_sc_c.get_width(), s_sc_d.get_width())
        w_col2 = max(s_sc_o.get_width(), s_sc_s.get_width())
        w_scores = w_col1 + 20 + w_col2
        
        max_w = max(w_row1, s_team_unit.get_width(), s_role.get_width(), s_kd.get_width(), w_scores)
        box_w = max_w + (PADDING * 2)
        
        # Calculate Box Height
        # Header
        h_header = s_name.get_height() + LINE_SPACING
        # Separator (imaginary or drawn)
        h_sep1 = 6
        # Identity
        h_ident = s_team_unit.get_height() + 2 + s_role.get_height() + 2 + s_loadout.get_height() + LINE_SPACING
        # Separator
        h_sep2 = 8
        # Stats
        h_stats = s_kd.get_height() + 4 + s_sc_c.get_height() + 2 + s_sc_d.get_height()
        
        box_h = PADDING + h_header + h_sep1 + h_ident + h_sep2 + h_stats + PADDING
        
        # -- Drawing --
        
        # Screen Clamp
        x, y = pos
        x += 16
        y += 16
        if x + box_w > self.screen_size[0]: x -= (box_w + 20)
        if y + box_h > self.screen_size[1]: y -= (box_h + 20)
        
        # Background & Border
        bg_rect = pygame.Rect(x, y, box_w, box_h)
        # Drop shadow
        pygame.draw.rect(self.screen, (0,0,0,100), (x+4, y+4, box_w, box_h), border_radius=6)
        
        bg_surf = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        pygame.draw.rect(bg_surf, BG_COLOR, bg_surf.get_rect(), border_radius=6)
        pygame.draw.rect(bg_surf, BORDER_COLOR, bg_surf.get_rect(), width=1, border_radius=6)
        self.screen.blit(bg_surf, (x, y))
        
        # Content Cursor
        cy = y + PADDING
        
        # 1. Header
        self.screen.blit(s_name, (x + PADDING, cy))
        # Level aligned right
        self.screen.blit(s_lvl, (x + box_w - PADDING - s_lvl.get_width(), cy + 4))
        cy += s_name.get_height() + LINE_SPACING
        
        # Line Separator
        pygame.draw.line(self.screen, BORDER_COLOR, (x+10, cy), (x+box_w-10, cy), 1)
        cy += h_sep1
        
        # 2. Identity
        self.screen.blit(s_role, (x + PADDING, cy))
        cy += s_role.get_height() + 2
        self.screen.blit(s_loadout, (x + PADDING, cy))
        cy += s_loadout.get_height() + 2
        self.screen.blit(s_team_unit, (x + PADDING, cy))
        cy += s_team_unit.get_height() + LINE_SPACING
        
        # Line Separator
        pygame.draw.line(self.screen, BORDER_COLOR, (x+10, cy), (x+box_w-10, cy), 1)
        cy += h_sep2
        
        # 3. Stats
        self.screen.blit(s_kd, (x + PADDING, cy))
        cy += s_kd.get_height() + 4
        
        # Grid for Scores
        col2_x = x + PADDING + w_col1 + 20
        
        self.screen.blit(s_sc_c, (x + PADDING, cy)) # Combat
        self.screen.blit(s_sc_o, (col2_x, cy))      # Offense
        cy += s_sc_c.get_height() + 2
        self.screen.blit(s_sc_d, (x + PADDING, cy)) # Defense
        self.screen.blit(s_sc_s, (col2_x, cy))      # Support

if __name__ == "__main__":
    pass
