import yaml
import os
import logging
from dataclasses import dataclass, field
from typing import List

logger = logging.getLogger(__name__)

@dataclass
class Server:
    host: str
    port: int
    password: str
    crcon_ws_url: str = ""
    crcon_api_token: str = ""

@dataclass
class Config:
    servers: List[Server] = field(default_factory=list)
    path: str = ""

    def save(self) -> None:
        pass

def load_config(path: str) -> Config:
    if not os.path.exists(path):
        logger.info("create-config")
        return Config(path=path)
    
    logger.info("read-existing-config")
    with open(path, 'r') as f:
        data = yaml.safe_load(f)
    
    servers = []
    for s_data in data.get('Servers', []):
        servers.append(Server(
            host=s_data['Host'],
            port=s_data['Port'],
            password=s_data['Password'],
            crcon_ws_url=s_data.get('CrconWsUrl', ''),
            crcon_api_token=s_data.get('CrconApiToken', '')
        ))

    return Config(servers=servers, path=path)
