"""A saved way to reach a game server: directly over RCON, or through CRCON."""

import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from lamacast.sources import CrconSource, RconSource


class Kind(StrEnum):
    RCON = "rcon"
    CRCON = "crcon"


@dataclass(frozen=True, slots=True)
class Connection:
    """`address` is host:port for RCON and the panel address for CRCON.

    `secret` is the RCON password or the CRCON token; it is left out of repr, so it cannot
    slip into a log or an error message by accident.
    """

    name: str
    kind: Kind
    address: str
    secret: str = field(repr=False)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def host(self) -> str:
        return self.address.rpartition(":")[0] or self.address

    @property
    def port(self) -> int:
        return int(self.address.rpartition(":")[2])

    def source(self) -> RconSource | CrconSource:
        if self.kind is Kind.CRCON:
            return CrconSource(self.address, self.secret)
        return RconSource(self.host, self.port, self.secret)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind.value,
            "address": self.address,
            "secret": self.secret,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Connection":
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            kind=Kind(data["kind"]),
            address=str(data["address"]),
            secret=str(data["secret"]),
        )
