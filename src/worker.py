import logging
import time
import threading
import os

from src.config import Server
from src.rcon_client import HLLRconClient
from src.log_stream import LogStreamManager

logger = logging.getLogger(__name__)

class Worker:
    def __init__(self, server_config: Server):
        self.config = server_config
        self.rcon = HLLRconClient(server_config.host, server_config.port, server_config.password)
        self.rcon.crcon_ws_url = server_config.crcon_ws_url
        self.rcon.crcon_api_token = server_config.crcon_api_token
        self.logger = logger.getChild(f"worker-{server_config.host}")
        self.stop_event = threading.Event()
        
        self.log_stream = None
        if server_config.crcon_ws_url:
            self.log_stream = LogStreamManager(server_config.crcon_ws_url, server_config.crcon_api_token)
            self.log_stream.subscribe("KILL", self._on_kill)
            self.log_stream.start()

    def _on_kill(self, log_data):
        msg = log_data.get('message', 'Unknown Kill')
        self.logger.info(f"KILL: {msg}")

    def run(self):
        self.logger.info("Starting player monitor")
        try:
            self.rcon.connect()
        except Exception:
            self.logger.error("Could not connect to RCON, retrying in loop")

        t_players = threading.Thread(target=self.poll_players)
        t_players.start()
        t_players.join()

    def stop(self):
        self.stop_event.set()
        self.rcon.close()

    def poll_players(self):
        os.system('cls' if os.name == 'nt' else 'clear')
        while not self.stop_event.is_set():
            try:
                players = self.rcon.get_players()
                # self.logger.info(players)
                for player in players:
                    self.logger.info(f"Player: {player.name} ({player.team}) - Position: X={player.position.x}, Y={player.position.y}, Z={player.position.z}")
            except Exception as e:
                self.logger.error(f"poll-players error: {e}")
            
            time.sleep(1)
