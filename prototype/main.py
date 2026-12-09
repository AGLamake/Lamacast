import logging
import sys

from src.config import load_config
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
        config = None

    if config and config.servers:
        for server_config in config.servers:
            # one viewer instance for now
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

if __name__ == "__main__":
    main()
