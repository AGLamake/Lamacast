import logging
import json
import os
from src.rcon_client import HLLRconClient
from src.config import load_config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_objectives():
    try:
        config = load_config("config.yml")
        # Config object has a 'servers' list
        server_config = config.servers[0]
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        return

    rcon = HLLRconClient(
        host=server_config.host,
        port=server_config.port,
        password=server_config.password
    )

    try:
        rcon.connect()
        
        # Test basic Known Good command
        logger.info("Testing 'get_players' (Known Good)...")
        players = rcon.get_players()
        logger.info(f"Players found: {len(players)}")
        
        if not players:
             logger.warning("Get players returned 0 or failed. Is the server running/compatible?")

        # Test 'slots' to verify mapping logic (XML: "get slots")
        logger.info("Testing 'slots' (Validation of mapping logic)...")
        req_body = {"Name": "slots", "Value": ""}
        rcon._send("GetServerInformation", req_body)
        resp = rcon._read()
        logger.info(f"Status: {resp.get('statusCode')}")
        if resp.get('statusCode') == 200:
             logger.info(f"Slots Body: {resp.get('contentBody')}")
        else:
             logger.warning("Slots command failed (500?). Mapping logic might be wrong for non-standard commands.")
        
    except Exception as e:
        logger.error(f"Test failed: {e}")
    finally:
        rcon.close()

if __name__ == "__main__":
    test_objectives()
