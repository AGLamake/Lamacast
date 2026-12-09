import json
import time
import os
import logging
from typing import List, Optional, Dict, Any
from src.rcon_client import Player, SessionInfo, WorldPosition
import traceback

logger = logging.getLogger(__name__)

class MatchReplayer:
    def __init__(self, recording_dir: str = "recordings"):
        self.recording_dir = recording_dir
        self.frames: List[Dict[str, Any]] = []
        self.current_frame_index = -1
        self.last_retrieved_index = -1
        self.is_playing = False
        self.playback_start_time = 0.0
        self.last_frame_time = 0.0
        self.loaded_filename = ""
        self.playback_speed = 1.0
        self.current_sim_time = 0.0

    def get_recordings(self) -> List[str]:
        """List available recording files."""
        if not os.path.exists(self.recording_dir):
            return []
        files = [f for f in os.listdir(self.recording_dir) if f.endswith(".jsonl")]
        files.sort(reverse=True) # Newest first
        return files

    def load_recording(self, filename: str) -> bool:
        """Load a recording file into memory."""
        filepath = os.path.join(self.recording_dir, filename)
        if not os.path.exists(filepath):
            logger.error(f"Recording not found: {filepath}")
            return False

        try:
            logger.info(f"Loading recording: {filepath}")
            self.frames = []
            with open(filepath, 'r', encoding='utf-8') as f:
                for line in f:
                    if line.strip():
                        self.frames.append(json.loads(line))
            
            self.loaded_filename = filename
            self.current_frame_index = 0
            self.current_sim_time = 0.0
            self.is_playing = False
            logger.info(f"Loaded {len(self.frames)} frames")
            return True
        except Exception as e:
            traceback.print_exc()
            logger.error(f"Failed to load recording: {e}")
            return False

    def play(self):
        if not self.frames: return
        
        # If at or near the end, reset to start
        total_duration = self.frames[-1].get("relative_time", 0.0) if self.frames else 0.0
        if self.current_sim_time >= total_duration - 0.1:
            self.current_sim_time = 0.0
            self.current_frame_index = 0
            
        self.is_playing = True
        self.playback_start_time = time.time() - (self.current_sim_time / self.playback_speed)

    def pause(self):
        self.is_playing = False

    def toggle_pause(self):
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def set_frame(self, index: int):
        if 0 <= index < len(self.frames):
            self.current_frame_index = index
            self.current_sim_time = self.frames[self.current_frame_index].get("relative_time", 0.0)
            if self.is_playing:
                # Reset start time anchor so playback continues smoothly from this state
                self.playback_start_time = time.time() - (self.current_sim_time / self.playback_speed)

    def seek_delta(self, seconds: float):
        """Seek forward or backward by N seconds."""
        if not self.frames: return
        
        # Get current time
        current_rel_time = 0.0
        if 0 <= self.current_frame_index < len(self.frames):
            current_rel_time = self.frames[self.current_frame_index].get("relative_time", 0.0)
        
        target_time = max(0.0, current_rel_time + seconds)
        self._seek_to_time(target_time)

    def seek_progress(self, progress: float):
        """Seek to a specific percentage (0.0 - 1.0)."""
        if not self.frames: return
        progress = max(0.0, min(1.0, progress))
        target_index = int(progress * (len(self.frames) - 1))
        self.set_frame(target_index)

    def _seek_to_time(self, target_time: float):
        """Find the closest frame to taxrget_time and jump to it."""
        if not self.frames: return
        
        # Simple linear search (can be optimized to binary search if huge files)
        best_diff = float('inf')
        best_idx = 0
        
        # Optimization: start searching from current index or 0 based on direction, 
        # but for simplicity and robustness we search all or use binary search. 
        # Given typical match length (1-2h) and 1fps, 3600-7200 frames. Linear is fine?
        # Let's do a simple scan.
        
        for i, frame in enumerate(self.frames):
            t = frame.get("relative_time", 0.0)
            diff = abs(t - target_time)
            if diff < best_diff:
                best_diff = diff
                best_idx = i
            else:
                # If diff starts increasing and we passed target, we can stop (frames are sorted by time)
                if t > target_time:
                    break
        
        self.set_frame(best_idx)

    def update(self):
        """Advance the frame based on elapsed time."""
        if not self.is_playing or not self.frames:
            return

        # Use continuous simulation time for update
        sim_time = self.get_sim_time()
        
        # Advance index until we find the frame matching sim time
        while self.current_frame_index < len(self.frames) - 1:
            next_frame_time = self.frames[self.current_frame_index + 1].get("relative_time", 0.0)
            if sim_time >= next_frame_time:
                self.current_frame_index += 1
            else:
                break
        
        if self.current_frame_index >= len(self.frames) - 1:
            # Loop or stop at end. 
            self.is_playing = False # Stop at end

    def get_progress(self) -> float:
        """Return 0.0 to 1.0 progress."""
        if not self.frames: return 0.0
        return self.current_frame_index / (len(self.frames) - 1)

    def _parse_frame(self, index: int) -> tuple[List[Player], Optional[SessionInfo], List[Dict[str, Any]], List[Dict[str, Any]], float]:
        if not self.frames or index < 0 or index >= len(self.frames):
            return [], None, [], [], 0.0

        frame = self.frames[index]
        f_time = frame.get("relative_time", 0.0)
        chat = frame.get("chat", [])
        kills = frame.get("kills", [])
        
        # Reconstruct SessionInfo
        s_data = frame.get("session")
        session = None
        if s_data:
            session = SessionInfo(
                server_name=s_data.get("server_name", ""),
                map_name=s_data.get("map_name", ""),
                player_count=s_data.get("player_count", 0),
                team_allied_score=s_data.get("team_allied_score", 0),
                team_axis_score=s_data.get("team_axis_score", 0),
                allied_faction=s_data.get("allied_faction", 0),
                axis_faction=s_data.get("axis_faction", 0)
            )
            
        # Reconstruct Players
        p_list = []
        for p_data in frame.get("players", []):
            pos_data = p_data.get("position", {})
            pos = WorldPosition(
                x=pos_data.get("x", 0.0),
                y=pos_data.get("y", 0.0),
                z=pos_data.get("z", 0.0)
            )
            p_list.append(Player(
                id=p_data.get("id"),
                name=p_data.get("name"),
                clantag=p_data.get("clantag"),
                team=p_data.get("team"),
                unit=p_data.get("unit"),
                role=p_data.get("role"),
                loadout=p_data.get("loadout"),
                role_id=p_data.get("role_id"),
                level=p_data.get("level"),
                kills=p_data.get("kills"),
                deaths=p_data.get("deaths"),
                combat_score=p_data.get("combat_score"),
                offense_score=p_data.get("offense_score"),
                defense_score=p_data.get("defense_score"),
                support_score=p_data.get("support_score"),
                position=pos
            ))
        return p_list, session, chat, kills, f_time

    def get_current_data(self) -> tuple[List[Player], Optional[SessionInfo], List[Dict[str, Any]], List[Dict[str, Any]], float, float, List[Player]]:
        """Return frame data plus next frame's players for interpolation."""
        p_list, session, chat, kills, f_time = self._parse_frame(self.current_frame_index)
        
        next_idx = self.current_frame_index + 1
        next_players = []
        next_time = f_time # Fallback
        
        if next_idx < len(self.frames):
            next_players, _, _, _, next_time = self._parse_frame(next_idx)

        self.last_retrieved_index = self.current_frame_index
        return p_list, session, chat, kills, f_time, next_time, next_players

    def get_sim_time(self) -> float:
        """Returns a continuous simulated timestamp for smooth interpolation."""
        if self.is_playing:
            now = time.time()
            self.current_sim_time = (now - self.playback_start_time) * self.playback_speed
        return self.current_sim_time
