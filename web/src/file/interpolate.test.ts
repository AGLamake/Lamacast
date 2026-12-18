import type { Frame, PlayerRow } from '../recording'
import { markersBetween } from './interpolate'

function row(id: string, pos: [number, number, number] | null): PlayerRow {
  return {
    id,
    name: id,
    side: 'allies',
    faction: 'US',
    clantag: '',
    unit: 'ABLE',
    role: 'Rifleman',
    loadout: '',
    level: 1,
    kills: 0,
    deaths: 0,
    team_kills: 0,
    vehicles_destroyed: 0,
    combat_score: 0,
    offense_score: 0,
    defense_score: 0,
    support_score: 0,
    pos,
  } as PlayerRow
}

const frame = (t: number, players: PlayerRow[]) => ({ t, session: {}, players }) as unknown as Frame

describe('markersBetween', () => {
  const before = frame(1000, [row('a', [0, 0, 0]), row('b', [0, 0, 0])])
  const after = frame(3000, [row('a', [1000, -2000, 0]), row('b', null)])

  it('puts a player on the way between two frames', () => {
    const [a] = markersBetween(before, after, 2000)
    expect(a).toMatchObject({ id: 'a', x: 500, y: -1000 })
  })

  it('stays within the two frames', () => {
    expect(markersBetween(before, after, 0)[0].x).toBe(0)
    expect(markersBetween(before, after, 9000)[0].x).toBe(1000)
  })

  it('leaves out someone who is off the map in either frame', () => {
    expect(markersBetween(before, after, 2000).map((marker) => marker.id)).toEqual(['a'])
    const gone = frame(3000, [])
    expect(markersBetween(before, gone, 2000)).toEqual([])
  })

  it('does not slide a respawning player across the map', () => {
    const far = frame(3000, [row('a', [80_000, 0, 0])])
    expect(markersBetween(before, far, 2000)[0].x).toBe(0)
  })

  it('works when both frames are the same moment', () => {
    expect(markersBetween(before, before, 1000)[0].x).toBe(0)
  })
})
