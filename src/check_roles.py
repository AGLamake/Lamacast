import logging
import json
import os
from src.rcon_client import HLLRconClient
from src.config import load_config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def check_roles():
    try:
        config = load_config("config.yml")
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
        logger.info("Connected to RCON. Fetching players...")
        players = rcon.get_players()
        logger.info(f"Found {len(players)} players. Analyzing roles...")
        
        # We need to access the RAW role ID, which isn't stored in the Player object directly in the same way 
        # (Wait, yes it is: p.role_id)
        
        seen_roles = {} # role_id -> list of loadouts
        
        for p in players:
            rid = p.role_id
            loadout = p.loadout
            
            if rid not in seen_roles:
                seen_roles[rid] = set()
            seen_roles[rid].add(loadout)
            
        logger.info("=== ROLE ID REPORT ===")
        for rid in sorted(seen_roles.keys()):
            loadouts = ", ".join(seen_roles[rid])
            logger.info(f"Role ID: {rid} | Loadouts: {loadouts}")
            
    except Exception as e:
        logger.error(f"Check failed: {e}")
    finally:
        rcon.close()

if __name__ == "__main__":
    check_roles()
