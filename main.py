import logging
import sys
import signal
import time
import threading
from typing import List

from src.config import load_config
from src.worker import Worker
from src.map_viewer import MapViewer
from src.rcon_client import HLLRconClient

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger(__name__)

def main():
    config_path = "./config.yml"
    for arg in sys.argv[1:]:
        if not arg.startswith("--"):
            config_path = arg
            break

    try:
        config = load_config(config_path)
    except Exception as e:
        logger.warning(f"Could not load config at {config_path}: {e}. Starting with Auth screen.")
        config = None # This line was missing in the user's provided diff, but is crucial for the logic below

    if config and config.servers:
        for server_config in config.servers:
            # For now, we only support one GUI instance in this wrapper
            rcon = HLLRconClient(server_config.host, server_config.port, server_config.password)
            rcon.crcon_ws_url = server_config.crcon_ws_url
            rcon.crcon_api_token = server_config.crcon_api_token
            viewer = MapViewer(rcon)
            viewer.run()
            break
    else:
        # Start fresh without pre-configured server
        viewer = MapViewer(None)
        viewer.run()

    # The following block with 'else: w = Worker(...)' was syntactically incorrect
    # and seems to be part of a headless mode that is not currently enabled in this file.
    # It is removed to fix the syntax.
    # If headless mode is to be re-enabled, this logic needs to be properly integrated.

    # Graceful shutdown (for workers if we ever re-enable headles mode in this file)
    workers = [] # Initialize workers list, as it's used below if --gui is not present

    if not "--gui" in sys.argv:
        logger.info(f"Started {len(workers)} workers")

        # Graceful shutdown
        stop_event = threading.Event()

        def signal_handler(sig, frame):
            logger.info("Graceful shutdown initiated")
            stop_event.set()
            for w in workers:
                w.stop()

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        while not stop_event.is_set():
            time.sleep(1)

        logger.info("Exiting")

if __name__ == "__main__":
    main()
