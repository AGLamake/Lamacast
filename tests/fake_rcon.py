"""A fake Hell Let Loose RCON v2 server for source tests; answers come from tests/fixtures/rcon."""

import asyncio
import base64
import json
import struct
import threading
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"
MAGIC = 0xDE450508
HEADER = struct.Struct("<III")


def read_fixture(name: str) -> Any:
    return json.loads((FIXTURES / "rcon" / f"{name}.json").read_text("utf-8"))


def xor(data: bytes, key: bytes | None) -> bytes:
    if not key:
        return data
    return bytes(byte ^ key[i % len(key)] for i, byte in enumerate(data))


class FakeRconServer:
    """Speaks the real wire protocol on localhost, so any RCON client can connect to it.

    Set `players`, `session` and `admin_log` to change the answers; `commands` lists every
    command received after login, to check that a client sends only reading ones.
    """

    password = "test-password"
    xor_key = b"lamacast-test-key"
    auth_token = "test-token"

    def __init__(self) -> None:
        self.players: dict[str, Any] = read_fixture("players")
        self.session: dict[str, Any] = read_fixture("session")
        self.admin_log: dict[str, Any] = read_fixture("admin_log")
        self.commands: list[tuple[str, Any]] = []
        self.host = "127.0.0.1"
        self.port = 0
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()

    def start(self) -> None:
        self._thread.start()
        self._server = self._call(asyncio.start_server(self._serve, self.host, 0))
        self.port = self._server.sockets[0].getsockname()[1]

    def stop(self) -> None:
        self.drop_clients()
        if self._server:
            self._loop.call_soon_threadsafe(self._server.close)
        self._call(asyncio.sleep(0.05))  # let the handlers see the closed connections
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join()
        self._loop.close()

    def drop_clients(self) -> None:
        """Close every open connection, as a server restart would."""
        for writer in list(self._writers):
            self._loop.call_soon_threadsafe(writer.close)

    def _call(self, coroutine: Any) -> Any:
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(timeout=5)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._writers.add(writer)
        key: bytes | None = None
        try:
            while True:
                header = await reader.readexactly(HEADER.size)
                magic, request_id, length = HEADER.unpack(header)
                assert magic == MAGIC
                request = json.loads(xor(await reader.readexactly(length), key))
                status, body = self._answer(request)
                response = {
                    "name": request["name"],
                    "version": 2,
                    "statusCode": status,
                    "statusMessage": "OK" if status == 200 else "Rejected",
                    "contentBody": body,
                }
                payload = xor(json.dumps(response, separators=(",", ":")).encode(), key)
                writer.write(HEADER.pack(MAGIC, request_id, len(payload)) + payload)
                await writer.drain()
                if request["name"] == "ServerConnect":
                    key = self.xor_key
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()

    def _answer(self, request: dict[str, Any]) -> tuple[int, str]:
        name, content = request["name"], request["contentBody"]
        if name == "ServerConnect":
            return 200, base64.b64encode(self.xor_key).decode()
        if name == "Login":
            if content == self.password:
                return 200, self.auth_token
            return 401, ""
        if request["authToken"] != self.auth_token:
            return 401, ""
        body: dict[str, Any] = json.loads(content) if content else {}
        self.commands.append((name, body))
        if name == "GetServerInformation" and body["Name"] == "players":
            return 200, json.dumps(self.players)
        if name == "GetServerInformation" and body["Name"] == "session":
            return 200, json.dumps(self.session)
        if name == "GetAdminLog":
            return 200, json.dumps(self.admin_log)
        return 400, ""
