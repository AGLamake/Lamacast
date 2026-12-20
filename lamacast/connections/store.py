"""The connections file: JSON sealed with AES-256-GCM.

The key is random and lives in the system keychain (Windows Credential Manager, macOS Keychain,
Secret Service on Linux), so a copy of the file alone opens nothing. Where there is no keychain
the key comes from a master password through scrypt, with a salt kept in the file.
"""

import base64
import json
import os
import sys
from pathlib import Path
from typing import Any, Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from lamacast.connections.model import Connection

FORMAT = "lamacast-connections"
VERSION = 1
AAD = f"{FORMAT}-v{VERSION}".encode()
SERVICE = "Lamacast"
ACCOUNT = "connections-key"
SCRYPT = {"n": 2**17, "r": 8, "p": 1}


class ConnectionsError(Exception):
    """The file cannot be opened: it is damaged, or its key is gone or wrong."""


class MasterPasswordError(ConnectionsError):
    """There is no keychain to hold the key, so a master password has to be given."""


class Keychain(Protocol):
    """The part of a keyring backend the store uses."""

    def get_password(self, service: str, username: str) -> str | None: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...


def system_keychain() -> Keychain | None:
    """The keychain of this system, or None where keyring found none that works."""
    import keyring
    from keyring.backends import fail, null

    backend = keyring.get_keyring()
    return None if isinstance(backend, fail.Keyring | null.Keyring) else backend


def default_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "Lamacast" / "connections.json"
    return Path.home() / ".local" / "share" / "lamacast" / "connections.json"


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def scrypt_key(password: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, **SCRYPT).derive(password.encode())


class ConnectionStore:
    """Reads and writes the list of connections; nothing secret reaches the disk unsealed.

    A file whose key cannot be found is never written over: the connections in it are still
    there for the day the key comes back.
    """

    def __init__(
        self,
        path: Path | None = None,
        *,
        keychain: Keychain | None = None,
        password: str | None = None,
    ) -> None:
        self.path = path or default_path()
        self._keychain = keychain
        self._password = password

    def load(self) -> list[Connection]:
        if not self.path.exists():
            return []
        box = self._read_box()
        key = self._key_for(box["key"])
        try:
            plain = AESGCM(key).decrypt(_unb64(box, "nonce"), _unb64(box, "data"), AAD)
        except InvalidTag:
            raise ConnectionsError("wrong master password, or the file is damaged") from None
        try:
            return [Connection.from_dict(item) for item in json.loads(plain)["connections"]]
        except (KeyError, TypeError, ValueError):
            raise ConnectionsError("the connections file is damaged") from None

    def save(self, connections: list[Connection]) -> None:
        header, key = self._key_to_write()
        nonce = os.urandom(12)
        plain = json.dumps({"connections": [c.to_dict() for c in connections]}).encode()
        box = {
            "format": FORMAT,
            "version": VERSION,
            "key": header,
            "nonce": b64(nonce),
            "data": b64(AESGCM(key).encrypt(nonce, plain, AAD)),
        }
        self._write(json.dumps(box, indent=1))

    def put(self, connection: Connection) -> None:
        """Add the connection, or replace the one with its id."""
        others = [c for c in self.load() if c.id != connection.id]
        self.save([*others, connection])

    def remove(self, connection_id: str) -> None:
        self.save([c for c in self.load() if c.id != connection_id])

    def _read_box(self) -> dict[str, Any]:
        try:
            box = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError) as error:
            raise ConnectionsError(f"cannot read {self.path.name}: {error}") from None
        if not isinstance(box, dict) or box.get("format") != FORMAT:
            raise ConnectionsError(f"{self.path.name} is not a connections file")
        if box.get("version") != VERSION:
            raise ConnectionsError(f"{self.path.name} is from another version of Lamacast")
        return box

    def _key_for(self, header: dict[str, Any]) -> bytes:
        if header.get("source") == "password":
            if self._password is None:
                raise MasterPasswordError("the connections are locked with a master password")
            return scrypt_key(self._password, _unb64(header, "salt"))
        if self._keychain is None:
            raise MasterPasswordError(
                "the key of the connections is in a keychain this system lacks"
            )
        stored = self._keychain.get_password(SERVICE, ACCOUNT)
        if stored is None:
            raise ConnectionsError("the key of the connections is gone from the keychain")
        return _keychain_key(stored)

    def _key_to_write(self) -> tuple[dict[str, Any], bytes]:
        """The key of the file as it is, or a new one for a new file."""
        if self.path.exists():
            header = self._read_box()["key"]
            return header, self._key_for(header)
        if self._keychain is not None:
            stored = self._keychain.get_password(SERVICE, ACCOUNT)
            if stored is None:
                stored = b64(AESGCM.generate_key(bit_length=256))
                self._keychain.set_password(SERVICE, ACCOUNT, stored)
            return {"source": "keychain"}, _keychain_key(stored)
        if self._password is None:
            raise MasterPasswordError("there is no keychain here: choose a master password")
        salt = os.urandom(16)
        return {"source": "password", "salt": b64(salt)}, scrypt_key(self._password, salt)

    def _write(self, text: str) -> None:
        """Write next to the file and swap it in, so a crash never leaves half a file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(text, "utf-8")
        if sys.platform != "win32":
            temporary.chmod(0o600)
        os.replace(temporary, self.path)


def _unb64(box: dict[str, Any], name: str) -> bytes:
    try:
        return base64.b64decode(box[name], validate=True)
    except (KeyError, TypeError, ValueError):
        raise ConnectionsError("the connections file is damaged") from None


def _keychain_key(stored: str) -> bytes:
    try:
        key = base64.b64decode(stored, validate=True)
    except ValueError:
        key = b""
    if len(key) != 32:
        raise ConnectionsError("the keychain holds something else under the key of the connections")
    return key
