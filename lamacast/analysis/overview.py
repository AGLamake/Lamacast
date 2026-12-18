"""The match as the map shows it, for every mode: points, who holds them, score or morale."""

from dataclasses import dataclass
from enum import StrEnum

from lamacast.analysis.capture import CaptureState, capture_state
from lamacast.analysis.zones import Presence, holder_by_presence, presence_at
from lamacast.catalog import Catalog, GameMap, Layer, Objective
from lamacast.model import Frame, GameMode, Session, Side


class ScoreKind(StrEnum):
    SCORE = "score"  # rows held or captured (Warfare, Offensive) or points (Skirmish)
    MORALE = "morale"  # Conquest


@dataclass(frozen=True, slots=True)
class Scoreboard:
    """What the two sides are shown with; `initial` is the starting morale in Conquest."""

    kind: ScoreKind
    allies: int
    axis: int
    initial: int = 0


@dataclass(frozen=True, slots=True)
class PointStatus:
    """A point worth showing, the row it is in and who stands on it."""

    objective: Objective
    row: int
    presence: Presence
    holder: Side


@dataclass(frozen=True, slots=True)
class MatchView:
    """Everything the map needs from one frame; `layer` is None when the map is not known."""

    layer: Layer | None
    state: CaptureState
    points: tuple[PointStatus, ...]
    scoreboard: Scoreboard


def locate(session: Session, catalog: Catalog) -> tuple[Layer, GameMap] | None:
    """The layer and map the session is playing, by the layer id the server reports."""
    layer = catalog.layer(session.map_name)
    game_map = catalog.game_map(layer.map_id) if layer else None
    return (layer, game_map) if layer and game_map else None


def scoreboard_of(session: Session, mode: GameMode) -> Scoreboard:
    """Conquest counts morale, every other mode counts score."""
    morale = session.morale
    if mode is GameMode.CONQUEST and morale is not None:
        return Scoreboard(ScoreKind.MORALE, morale.allies, morale.axis, morale.initial)
    return Scoreboard(ScoreKind.SCORE, session.allied_score, session.axis_score)


def match_view(frame: Frame, catalog: Catalog) -> MatchView:
    """Points in play with the people on them, the row owners and the score or morale."""
    session = frame.session
    found = locate(session, catalog)
    if found is None:
        empty = CaptureState((), (Side.NONE,) * 5)
        return MatchView(None, empty, (), scoreboard_of(session, session.mode))
    layer, game_map = found
    state = capture_state(layer, game_map, session)
    points = tuple(
        _status(point, row, frame) for row in state.contested for point in layer.layout.sectors[row]
    )
    return MatchView(layer, state, points, scoreboard_of(session, layer.mode))


def _status(point: Objective, row: int, frame: Frame) -> PointStatus:
    presence = presence_at(point, frame.players)
    return PointStatus(point, row, presence, holder_by_presence(presence))
