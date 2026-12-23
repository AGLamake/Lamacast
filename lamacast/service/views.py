"""What a stream shows and how late: everything to admins, less to anyone else.

A live stream of both teams is a ready-made cheat, so what must stay hidden is cut here, before
it is encoded. Players, sessions and vehicles are built field by field and event types are listed,
so whatever is added to the model stays hidden until it is added here too.
"""

import dataclasses
from typing import Any, Protocol

from lamacast.analysis import Vehicle, side_stats
from lamacast.model import (
    AnyEvent,
    Connect,
    Disconnect,
    Frame,
    Kill,
    LevelUp,
    MatchEnd,
    MatchStart,
    ObjectiveCaptured,
    Player,
    PlayerRef,
    PlayerScore,
    RoleChange,
    Session,
    Side,
    TeamSwitch,
    UnitCreated,
    UnitDisbanded,
    UnitSwitch,
    WarmupEnded,
)
from lamacast.service.update import Update

MIN_PUBLIC_DELAY = 180.0  # seconds; garrisons outlive any bearable delay, so they are cut as well
PUBLIC_DELAY = 300.0
MAX_PUBLIC_DELAY = 3600.0

OPEN_EVENTS = (
    Kill,
    Connect,
    Disconnect,
    TeamSwitch,
    MatchStart,
    MatchEnd,
    ObjectiveCaptured,
    WarmupEnded,
)
TEAM_EVENTS = (RoleChange, UnitSwitch, UnitCreated, UnitDisbanded, LevelUp, PlayerScore)


class View(Protocol):
    """What clients of a hub may see."""

    @property
    def name(self) -> str:
        """The kind of view, told to clients: admin, public or team."""
        ...

    @property
    def delay(self) -> float:
        """Seconds to hold every update before clients get it."""
        ...

    def show(self, update: Update) -> Update:
        """The update without what the clients must not know."""
        ...


class AdminView:
    """Everything, at once."""

    name = "admin"
    delay = 0.0

    def show(self, update: Update) -> Update:
        return update


class PublicView:
    """Both teams, minutes late, without spawn points, chat, admin actions and player ids."""

    name = "public"

    def __init__(self, delay: float = PUBLIC_DELAY) -> None:
        if not MIN_PUBLIC_DELAY <= delay <= MAX_PUBLIC_DELAY:
            raise ValueError("the delay of a public stream must be from 3 to 60 minutes")
        self.delay = delay
        self._numbers = Numbers()

    def show(self, update: Update) -> Update:
        players = tuple(open_player(p, self._numbers) for p in update.frame.players)
        return Update(
            frame=Frame(update.frame.t, open_session(update.frame.session), players),
            events=tuple(
                without_ids(event, self._numbers)
                for event in update.events
                if isinstance(event, OPEN_EVENTS + TEAM_EVENTS)
            ),
            spawns=(),
            vehicles=tuple(open_vehicle(v, self._numbers) for v in update.vehicles),
            active_points=update.active_points,
            allies=side_stats(players, Side.ALLIES),
            axis=side_stats(players, Side.AXIS),
        )


class TeamView:
    """At once, but only what the team of one player knows.

    The team is the one the player is on right now: sides change between matches. While the
    player is not on the server or has no team, no team is shown.
    """

    name = "team"
    delay = 0.0

    def __init__(self, player_id: str) -> None:
        self._player_id = player_id
        self._numbers = Numbers()

    def show(self, update: Update) -> Update:
        streamer = update.frame.get(self._player_id)
        own = streamer.side if streamer and streamer.side is not Side.NONE else None
        players = tuple(
            open_player(p, self._numbers) if p.side is own else opponent(p, self._numbers)
            for p in update.frame.players
        )
        return Update(
            frame=Frame(update.frame.t, open_session(update.frame.session), players),
            events=tuple(
                without_ids(event, self._numbers)
                for event in update.events
                if isinstance(event, OPEN_EVENTS)
                or (isinstance(event, TEAM_EVENTS) and side_of(event) is own)
            ),
            spawns=tuple(spawn for spawn in update.spawns if spawn.side is own),
            vehicles=tuple(
                open_vehicle(v, self._numbers) for v in update.vehicles if v.side is own
            ),
            active_points=update.active_points,
            allies=side_stats(players, Side.ALLIES),
            axis=side_stats(players, Side.AXIS),
        )


class Numbers:
    """Stands in for player ids: a number that means nothing outside the stream."""

    def __init__(self) -> None:
        self._given: dict[str, str] = {}

    def of(self, player_id: str) -> str:
        return self._given.setdefault(player_id, str(len(self._given) + 1))


def open_player(player: Player, numbers: Numbers) -> Player:
    return Player(
        id=numbers.of(player.id),
        name=player.name,
        side=player.side,
        faction=player.faction,
        clan_tag=player.clan_tag,
        unit=player.unit,
        role=player.role,
        loadout=player.loadout,
        level=player.level,
        kills=player.kills,
        deaths=player.deaths,
        team_kills=player.team_kills,
        vehicles_destroyed=player.vehicles_destroyed,
        score=player.score,
        position=player.position,
    )


def opponent(player: Player, numbers: Numbers) -> Player:
    return Player(
        id=numbers.of(player.id),
        name=player.name,
        side=player.side,
        faction=player.faction,
        clan_tag=player.clan_tag,
        kills=player.kills,
        deaths=player.deaths,
    )


def open_session(session: Session) -> Session:
    return Session(
        server_name=session.server_name,
        map_name=session.map_name,
        mode=session.mode,
        allied_faction=session.allied_faction,
        axis_faction=session.axis_faction,
        allied_score=session.allied_score,
        axis_score=session.axis_score,
        morale=session.morale,
        match_time=session.match_time,
        remaining_time=session.remaining_time,
        allied_players=session.allied_players,
        axis_players=session.axis_players,
        max_players=session.max_players,
        queue=session.queue,
        max_queue=session.max_queue,
    )


def open_vehicle(vehicle: Vehicle, numbers: Numbers) -> Vehicle:
    crew = tuple(numbers.of(player_id) for player_id in vehicle.crew)
    return Vehicle(vehicle.side, vehicle.unit, vehicle.x, vehicle.y, vehicle.kind, crew)


def without_ids(event: AnyEvent, numbers: Numbers) -> AnyEvent:
    refs: dict[str, Any] = {
        field.name: PlayerRef(numbers.of(ref.id), ref.name, ref.side)
        for field in dataclasses.fields(event)
        if isinstance(ref := getattr(event, field.name), PlayerRef)
    }
    return dataclasses.replace(event, **refs)


def side_of(event: AnyEvent) -> Side | None:
    if isinstance(event, UnitCreated | UnitDisbanded):
        return event.side
    if isinstance(event, RoleChange | UnitSwitch | LevelUp | PlayerScore):
        return event.player.side
    return None
