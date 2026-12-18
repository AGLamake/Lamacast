"""Kills, deaths and score for a player, a squad or a whole side, as the scoreboard shows them."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from lamacast.model import Player, Score, Side


@dataclass(frozen=True, slots=True)
class Stats:
    """Totals over some players; the server keeps the numbers, we only add them up."""

    size: int = 0
    kills: int = 0
    deaths: int = 0
    team_kills: int = 0
    score: Score = field(default_factory=Score)

    @property
    def kd(self) -> float:
        """Kills per death; with no deaths yet it is just the kills."""
        return self.kills / self.deaths if self.deaths else float(self.kills)


def stats_of(players: Iterable[Player]) -> Stats:
    group = list(players)
    return Stats(
        size=len(group),
        kills=sum(p.kills for p in group),
        deaths=sum(p.deaths for p in group),
        team_kills=sum(p.team_kills for p in group),
        score=Score(
            combat=sum(p.score.combat for p in group),
            offense=sum(p.score.offense for p in group),
            defense=sum(p.score.defense for p in group),
            support=sum(p.score.support for p in group),
        ),
    )


def side_stats(players: Iterable[Player], side: Side) -> Stats:
    return stats_of(p for p in players if p.side is side)


def squad_stats(players: Iterable[Player], side: Side) -> dict[str, Stats]:
    """Stats of each squad of one side, by squad name; players without a squad are left out."""
    squads: dict[str, list[Player]] = {}
    for player in players:
        if player.side is side and player.unit:
            squads.setdefault(player.unit, []).append(player)
    return {unit: stats_of(members) for unit, members in squads.items()}
