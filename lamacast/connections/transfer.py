"""One connection as a line of text, sealed with a password, to hand to someone else.

The line is `lcx1.` and base64url of a 16-byte salt, a 12-byte nonce and AES-256-GCM ciphertext;
the key comes from the password through scrypt. The expiry is inside the ciphertext, so it cannot
be changed without the password. The parameters here are part of `lcx1` and never change.
"""

import base64
import json
import os
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from lamacast.connections.model import Connection, ExpiredError, Kind

PREFIX = "lcx1."
AAD = b"lamacast-export-v1"
SCRYPT = {"n": 2**17, "r": 8, "p": 1}
SALT = 16
NONCE = 12
MIN_PASSWORD = 8


class TransferError(Exception):
    """The connection cannot be exported, or the text cannot be opened."""


def export_connection(connection: Connection, password: str, hours: int | None = None) -> str:
    """Seal the connection; whoever imports it can use it for `hours`, or always without them."""
    if connection.imported:
        raise TransferError("an imported connection cannot be exported again")
    if len(password) < MIN_PASSWORD:
        raise TransferError(f"the password needs at least {MIN_PASSWORD} characters")
    fields = {
        "name": connection.name,
        "kind": connection.kind.value,
        "address": connection.address,
        "secret": connection.secret,
        "expires": int((time.time() + hours * 3600) * 1000) if hours else None,
    }
    salt, nonce = os.urandom(SALT), os.urandom(NONCE)
    sealed = AESGCM(_key(password, salt)).encrypt(nonce, json.dumps(fields).encode(), AAD)
    return PREFIX + base64.urlsafe_b64encode(salt + nonce + sealed).decode().rstrip("=")


def import_connection(text: str, password: str) -> Connection:
    """Open what `export_connection` made; the connection gets an id of its own here."""
    text = "".join(text.split())  # messengers break long lines
    if not text.startswith(PREFIX):
        raise TransferError("this is not a connection exported from Lamacast")
    body = text.removeprefix(PREFIX)
    try:
        data = base64.b64decode(body + "=" * (-len(body) % 4), altchars=b"-_", validate=True)
    except ValueError:
        raise TransferError("the exported text is damaged or incomplete") from None
    salt, nonce, sealed = data[:SALT], data[SALT : SALT + NONCE], data[SALT + NONCE :]
    if not sealed:
        raise TransferError("the exported text is damaged or incomplete")
    try:
        plain = AESGCM(_key(password, salt)).decrypt(nonce, sealed, AAD)
    except InvalidTag:
        raise TransferError("wrong password, or the exported text is damaged") from None
    connection = _parse(plain)
    if connection.expired:
        raise ExpiredError
    return connection


def _parse(plain: bytes) -> Connection:
    try:
        fields = json.loads(plain)
        expires = fields["expires"]
        return Connection(
            name=str(fields["name"]),
            kind=Kind(fields["kind"]),
            address=str(fields["address"]),
            secret=str(fields["secret"]),
            imported=True,
            expires=None if expires is None else int(expires),
        )
    except (KeyError, TypeError, ValueError):
        raise TransferError("the exported text is damaged or incomplete") from None


def _key(password: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, **SCRYPT).derive(password.encode())
