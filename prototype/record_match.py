import logging
import sys
import time
import signal
import argparse
import re
import threading
from src.config import load_config
from src.rcon_client import HLLRconClient
from src.match_recorder import MatchRecorder
from src.log_stream import LogStreamManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("MatchRecorder")

def main():
    parser = argparse.ArgumentParser(description="Standalone Match Recorder for HLL")
    parser.add_argument("--config", default="./config.yml", help="Path to config file")
    parser.add_argument("--interval", type=float, default=1.0, help="Recording interval in seconds")
    args = parser.parse_args()

    try:
        config = load_config(args.config)
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        return

    if not config.servers:
        logger.error("No servers found in config")
        return

    # Use the first server
    server_config = config.servers[0]
    logger.info(f"Connecting to {server_config.host}:{server_config.port}...")

    rcon = HLLRconClient(server_config.host, server_config.port, server_config.password)
    rcon.crcon_ws_url = server_config.crcon_ws_url
    rcon.crcon_api_token = server_config.crcon_api_token
    
    # feeds
    chat_feed = []
    kill_feed = []
    chat_lock = threading.Lock()
    kill_lock = threading.Lock()
    
    # Current players for chat resolution
    current_players_list = []
    players_lock = threading.Lock()

    def _on_kill(log_data):
        with kill_lock:
            log_data['entry_time'] = time.time()
            kill_feed.insert(0, log_data)
            if len(kill_feed) > 10: 
                kill_feed[:] = kill_feed[:10]

    def _on_chat(log_data):
        message = log_data.get('message', '')
        message = re.sub(r'\s+[\(\[][a-zA-Z0-9]{10,}[\)\]]$', '', message.strip()).strip()
        log_data['message'] = message
        log_data['squad'] = None
        log_data['is_unit_chat'] = False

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
        elif ":" in message:
            parts = message.split(':', 1)
            log_data['player'] = parts[0].strip()
            msg_text = parts[1].strip()
            log_data['message'] = re.sub(r'\s+[\(\[][a-zA-Z0-9]{10,}[\)\]]$', '', msg_text).strip()

        # Identity Resolution
        p_name = log_data.get('player', 'Unknown')
        with players_lock:
            snap_players = list(current_players_list)
        
        target = p_name.strip().lower()
        p_info = next((p for p in snap_players if p.name.strip().lower() == target), None)
        
        if p_info:
            log_data['squad'] = p_info.unit if p_info.unit and p_info.unit != "None" else "No Unit"
            t = p_info.team.lower()
            if any(x in t for x in ['germany', 'axis', 'dak']):
                log_data['color'] = (255, 70, 70) 
            elif any(x in t for x in ['us', 'allies', 'soviet', 'britain', 'uk']):
                log_data['color'] = (70, 130, 255) 
            else:
                log_data['color'] = (200, 200, 200)

        with chat_lock:
            log_data['entry_time'] = time.time()
            chat_feed.insert(0, log_data)
            if len(chat_feed) > 20: 
                chat_feed[:] = chat_feed[:20]

    # Initialize Log Stream
    log_stream = None
    if rcon.crcon_ws_url:
        log_stream = LogStreamManager(rcon.crcon_ws_url, rcon.crcon_api_token)
        log_stream.subscribe("KILL", _on_kill)
        for action in ["CHAT", "CAMERA", "ADMIN PERMA BANNED", "ADMIN IDLE", "ADMIN ANTI-CHEAT", "ADMIN BANNED", "ADMIN MISC", "ADMIN"]:
            log_stream.subscribe(action, _on_chat)
        log_stream.start()

    # Initialize Recorder
    recorder = MatchRecorder()
    
    # Graceful shutdown handler
    stop_event = False
    
    def signal_handler(sig, frame):
        nonlocal stop_event
        logger.info("Stopping recording...")
        stop_event = True

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    logger.info("Starting recording loop. Press Ctrl+C to stop.")
    
    last_map_name = None
    
    try:
        while not stop_event:
            loop_start = time.time()
            
            try:
                # 1. Fetch Data
                players = rcon.get_players()
                session = rcon.get_session_info()
                
                if session:
                    # 2. Check Map Change
                    if recorder.is_recording:
                        if (last_map_name and session.map_name != last_map_name) or \
                                (last_map_name and session.map_name == last_map_name and session.match_time == "1:30:00"):
                            logger.info(f"Map changed: {last_map_name} -> {session.map_name}. Split recording.")
                            recorder.stop_recording()
                            last_map_name = None
                    
                    # 3. Start Recording if not active
                    if not recorder.is_recording:
                        filename = recorder.start_recording(map_name=session.map_name, server_name=session.server_name)
                        if filename:
                            last_map_name = session.map_name
                            logger.info(f"Recording started: {filename} (Map: {last_map_name})")
                    
                    # 4. Record Frame
                    if recorder.is_recording:
                        with players_lock:
                            current_players_list = list(players)
                        with chat_lock:
                            chat_snap = list(chat_feed)
                        with kill_lock:
                            kill_snap = list(kill_feed)
                        recorder.record_frame(players, session, chat_snap, kill_snap)
                
                else:
                    logger.warning("No session info available")

            except Exception as e:
                logger.error(f"Error in recording loop: {e}")

            # Sleep for remainder of interval
            elapsed = time.time() - loop_start
            sleep_time = max(0.0, args.interval - elapsed)
            time.sleep(sleep_time)
            
    finally:
        if log_stream:
            log_stream.stop()
        if recorder.is_recording:
            recorder.stop_recording()
        logger.info("Recording finished.")

if __name__ == "__main__":
    main()
