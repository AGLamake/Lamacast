"""Frames as rows: a full key row, then only what changed since the previous frame."""

from typing import Any

from lamacast.model import Frame, frame_from_dict, player_to_dict, session_to_dict

Json = dict[str, Any]
POS = "pos"


def scaled(player: Json, scale: int) -> Json:
    """Player fields with the position in recording units instead of centimetres."""
    place = player[POS]
    fields = dict(player)
    fields[POS] = None if place is None else [round(v / scale) for v in place]
    return fields


class FrameEncoder:
    """Turns frames into rows. Players get a number in order of first appearance."""

    def __init__(self, scale: int) -> None:
        self.scale = scale
        self._numbers: dict[str, int] = {}
        self._players: dict[int, Json] = {}
        self._session: Json = {}

    def key(self, frame: Frame) -> Json:
        """A row that holds everything; the reader forgets what came before it."""
        self._session = session_to_dict(frame.session)
        self._players = self._current(frame)
        return {
            "k": "key",
            "t": frame.t,
            "s": self._session,
            "p": {str(n): fields for n, fields in self._players.items()},
        }

    def delta(self, frame: Frame) -> Json:
        """A row with the changes since the last row, empty parts left out."""
        row: Json = {"k": "frame", "t": frame.t}
        session = session_to_dict(frame.session)
        if changed := {k: v for k, v in session.items() if self._session.get(k) != v}:
            row["s"] = changed
        self._session = session
        current = self._current(frame)
        changes: dict[str, Json] = {}
        moves: list[int] = []
        for n, fields in current.items():
            old = self._players.get(n)
            if old is None:
                changes[str(n)] = fields
            elif diff := {k: v for k, v in fields.items() if old[k] != v}:
                if diff.keys() == {POS} and old[POS] is not None and fields[POS] is not None:
                    moves += [
                        n,
                        *(new - was for new, was in zip(fields[POS], old[POS], strict=True)),
                    ]
                else:
                    changes[str(n)] = diff
        if changes:
            row["p"] = changes
        if moves:
            row["m"] = moves
        if gone := [n for n in self._players if n not in current]:
            row["l"] = gone
        self._players = current
        return row

    def _current(self, frame: Frame) -> dict[int, Json]:
        return {
            self._numbers.setdefault(p.id, len(self._numbers)): scaled(
                player_to_dict(p), self.scale
            )
            for p in frame.players
        }


class FrameDecoder:
    """Rebuilds frames from rows; start every chunk of a file with a fresh decoder."""

    def __init__(self, scale: int) -> None:
        self.scale = scale
        self._session: Json = {}
        self._players: dict[int, Json] = {}

    def apply(self, row: Json) -> Frame:
        """The frame after this row; raises KeyError, TypeError or ValueError on a broken row."""
        if row["k"] == "key":
            self._session = dict(row["s"])
            self._players = {int(n): dict(fields) for n, fields in row["p"].items()}
        else:
            self._session |= row.get("s", {})
            for n, fields in row.get("p", {}).items():
                self._players.setdefault(int(n), {}).update(fields)
            moves = row.get("m", [])
            for i in range(0, len(moves), 4):
                player = self._players[moves[i]]
                player[POS] = [
                    v + d for v, d in zip(player[POS], moves[i + 1 : i + 4], strict=True)
                ]
            for n in row.get("l", []):
                del self._players[n]
        return self._frame(row["t"])

    def _frame(self, t: int) -> Frame:
        players = []
        for fields in self._players.values():
            place = fields[POS]
            players.append(
                fields | {POS: None if place is None else [v * self.scale for v in place]}
            )
        return frame_from_dict({"t": t, "session": self._session, "players": players})
