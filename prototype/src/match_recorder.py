import json
import time
import os
import logging
from dataclasses import asdict
from typing import List, Optional
from src.rcon_client import Player, SessionInfo

logger = logging.getLogger(__name__)

class MatchRecorder:
    def __init__(self, recording_dir: str = "recordings"):
        self.recording_dir = recording_dir
        self.is_recording = False
        self.file_handle = None
        self.start_time = 0.0

        if not os.path.exists(self.recording_dir):
            os.makedirs(self.recording_dir)

    def start_recording(self, map_name: str = "", server_name: str = "") -> str:
        """Start recording to a new file. Returns the filename."""
        if self.is_recording:
            return ""

        timestamp = time.strftime("%d.%m.%Y %H-%M")

        # Sanitize map name
        safe_map = "".join(c for c in map_name if c.isalnum() or c in (' ', '_', '-')).strip().replace(' ', '_')
        if not safe_map:
            safe_map = "unknown_map"

        bad_chars = ['<', '>', ':', '"', '/', '\\', '|', '?', '*']
        for char in bad_chars:
            server_name = server_name.replace(char, '')

        filename = f"{server_name} - {safe_map} - {timestamp}.jsonl"
        filepath = os.path.join(self.recording_dir, filename)

        try:
            self.file_handle = open(filepath, 'w', encoding='utf-8')
            self.is_recording = True
            self.start_time = time.time()
            logger.info(f"Started recording to {filepath}")
            return filename
        except Exception as e:
            logger.error(f"Failed to start recording: {e}")
            return ""

    def stop_recording(self):
        """Stop the current recording."""
        if self.file_handle:
            try:
                self.file_handle.close()
            except:
                pass
            self.file_handle = None

        self.is_recording = False
        logger.info("Stopped recording")

    def record_frame(self, players: List[Player], session: Optional[SessionInfo],
                     chat_feed: Optional[List[dict]] = None, kill_feed: Optional[List[dict]] = None):
        """Record a single frame of game state."""
        if not self.is_recording or not self.file_handle:
            return

        try:
            # Create a serializable snapshot
            # We convert dataclasses to dicts
            frame_data = {
                "timestamp": time.time(),
                "relative_time": time.time() - self.start_time,
                "session": asdict(session) if session else None,
                "players": [asdict(p) for p in players],
                "chat": chat_feed if chat_feed is not None else [],
                "kills": kill_feed if kill_feed is not None else []
            }

            # Write as a single line JSON
            json.dump(frame_data, self.file_handle)
            self.file_handle.write('\n')
            self.file_handle.flush()  # Ensure data is written

        except Exception as e:
            logger.error(f"Error recording frame: {e}")
