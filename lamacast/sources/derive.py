"""Log events the server does not announce but the frames show: roles, squads, levels, captures."""

import dataclasses
from collections.abc import Iterable

from lamacast.model import (
    AnyEvent,
    Chat,
    Frame,
    GameMode,
    LevelUp,
    ObjectiveCaptured,
    Player,
    PlayerScore,
    RoleChange,
    Side,
    UnitCreated,
    UnitDisbanded,
    UnitSwitch,
)
from lamacast.model.players import PlayerRef

POINT_MODES = {GameMode.WARFARE, GameMode.OFFENSIVE}


class FrameWatch:
    """The last two frames a live source read, for what only the frames can tell."""

    def __init__(self) -> None:
        self._frames: list[Frame] = []
        self._derived_from: Frame | None = None

    def add(self, frame: Frame) -> None:
        self._frames = [*self._frames[-1:], frame]

    def derived(self) -> list[AnyEvent]:
        """What the last two frames show that the log does not say, once per frame."""
        if not self._frames or self._frames[-1] is self._derived_from:
            return []
        self._derived_from = self._frames[-1]
        previous = self._frames[-2] if len(self._frames) > 1 else None
        return derive_events(previous, self._frames[-1])

    def with_units(self, events: list[AnyEvent]) -> list[AnyEvent]:
        """Squad chat lines say nothing of the squad; the latest frame knows it."""
        if not self._frames:
            return events
        units = {p.id: p.unit for p in self._frames[-1].players}
        return [
            dataclasses.replace(event, unit=units.get(event.player.id, ""))
            if isinstance(event, Chat) and event.channel.value == "unit"
            else event
            for event in events
        ]


def derive_events(previous: Frame | None, frame: Frame) -> list[AnyEvent]:
    """What changed between two frames, placed at the time of the later one.

    Players are taken by id so that the order never depends on how a frame lists them.
    """
    if previous is None:
        return []
    if previous.session.map_name != frame.session.map_name:
        return _scores(previous.players, frame.t)
    events: list[AnyEvent] = []
    events += _players(previous, frame)
    events += _units(previous, frame)
    events += _objective(previous, frame)
    here = {p.id for p in frame.players}
    events += _scores([p for p in previous.players if p.id not in here], frame.t)
    return events


def _ref(player: Player) -> PlayerRef:
    return PlayerRef(player.id, player.name, player.side)


def _players(previous: Frame, frame: Frame) -> list[AnyEvent]:
    events: list[AnyEvent] = []
    earlier = {p.id: p for p in previous.players}
    for player in sorted(frame.players, key=lambda p: p.id):
        before = earlier.get(player.id)
        if before is None:
            continue
        ref = _ref(player)
        if player.role != before.role and player.role:
            events.append(RoleChange(t=frame.t, player=ref, old=before.role, new=player.role))
        if player.unit != before.unit:
            events.append(UnitSwitch(t=frame.t, player=ref, old=before.unit, new=player.unit))
        if player.level > before.level > 0:
            events.append(LevelUp(t=frame.t, player=ref, old=before.level, new=player.level))
    return events


def _units(previous: Frame, frame: Frame) -> list[AnyEvent]:
    before, now = _unit_names(previous), _unit_names(frame)
    created: list[AnyEvent] = [
        UnitCreated(t=frame.t, side=side, unit=unit) for side, unit in sorted(now - before)
    ]
    gone: list[AnyEvent] = [
        UnitDisbanded(t=frame.t, side=side, unit=unit) for side, unit in sorted(before - now)
    ]
    return created + gone


def _unit_names(frame: Frame) -> set[tuple[Side, str]]:
    return {(p.side, p.unit) for p in frame.players if p.unit and p.side is not Side.NONE}


def _objective(previous: Frame, frame: Frame) -> list[AnyEvent]:
    before, now = previous.session, frame.session
    if now.mode not in POINT_MODES:
        return []
    if now.allied_score > before.allied_score:
        side = Side.ALLIES
    elif now.axis_score > before.axis_score:
        side = Side.AXIS
    else:
        return []  # a point that only fell back to neutral is not a capture
    return [
        ObjectiveCaptured(
            t=frame.t, side=side, allied_score=now.allied_score, axis_score=now.axis_score
        )
    ]


def _scores(players: Iterable[Player], t: int) -> list[AnyEvent]:
    """Players who left or whose match ended: the log prints their score then."""
    return [
        PlayerScore(t=t, player=_ref(p), score=p.score, kills=p.kills, deaths=p.deaths)
        for p in sorted(players, key=lambda p: p.id)
    ]
