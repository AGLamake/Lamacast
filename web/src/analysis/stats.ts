import type { PlayerRow } from '../recording'

export interface Stats {
  size: number
  kills: number
  deaths: number
  teamKills: number
  combat: number
  offense: number
  defense: number
  support: number
}

export type Side = 'allies' | 'axis'

/** Kills per death; with no deaths yet it is just the kills. */
export function kd(stats: Pick<Stats, 'kills' | 'deaths'>): number {
  return stats.deaths ? stats.kills / stats.deaths : stats.kills
}

/** Totals over some players; the server keeps the numbers, we only add them up. */
export function statsOf(players: readonly PlayerRow[]): Stats {
  const sum = (pick: (p: PlayerRow) => number) => players.reduce((n, p) => n + pick(p), 0)
  return {
    size: players.length,
    kills: sum((p) => p.kills),
    deaths: sum((p) => p.deaths),
    teamKills: sum((p) => p.team_kills),
    combat: sum((p) => p.combat_score),
    offense: sum((p) => p.offense_score),
    defense: sum((p) => p.defense_score),
    support: sum((p) => p.support_score),
  }
}

export function sidePlayers(players: readonly PlayerRow[], side: Side): PlayerRow[] {
  return players.filter((p) => p.side === side)
}

/** Stats of each squad of one side, by squad name; players without a squad are left out. */
export function squadStats(players: readonly PlayerRow[], side: Side): Map<string, Stats> {
  const squads = new Map<string, PlayerRow[]>()
  for (const p of sidePlayers(players, side)) {
    if (!p.unit) continue
    squads.set(p.unit, [...(squads.get(p.unit) ?? []), p])
  }
  return new Map([...squads].map(([unit, members]) => [unit, statsOf(members)]))
}
