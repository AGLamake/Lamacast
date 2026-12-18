"""A frame is the full state of the match at one moment."""

from collections.abc import Iterable
from dataclasses import dataclass

from lamacast.model.players import Player
from lamacast.model.session import Session


@dataclass(frozen=True, slots=True)
class Frame:
    """Session and all players at `t` ms from the start of the recording."""

    t: int
    session: Session
    players: tuple[Player, ...]

    @classmethod
    def build(cls, t: int, session: Session, players: Iterable[Player]) -> "Frame":
        """Make a frame; a player listed twice keeps the last entry (the server does this)."""
        unique = {player.id: player for player in players}
        return cls(t, session, tuple(unique.values()))

    def get(self, player_id: str) -> Player | None:
        return next((p for p in self.players if p.id == player_id), None)
