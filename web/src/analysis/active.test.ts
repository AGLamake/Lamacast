import { type Objective, findLayer } from '../catalog'
import type { Frame, PlayerRow, SessionRow } from '../recording'
import { ActiveTracker, Gauge, UNKNOWN } from './active'
import type { Owner } from './territory'

const LAYER = 'kharkov_warfare'
const [first, second, third] = findLayer(LAYER)!.layout.sectors[2]

const on = (point: Objective, side: string) => ({ side, pos: point.pos }) as PlayerRow

/** Outside the circle, in the same four squares. */
function beside(point: Objective, side: string): PlayerRow {
  const away = point.radius + 500
  const [x, y, z] = point.pos
  const step = (x + 100_000) % 40_000 < 20_000 ? away : -away
  return { side, pos: [x + step, y, z] } as PlayerRow
}

function frame(seconds: number, score: [number, number], ...players: PlayerRow[]): Frame {
  const session = { map: LAYER, allied_score: score[0], axis_score: score[1] } as SessionRow
  return { t: seconds * 1000, session, players }
}

/** The players stand still for two minutes until the axis takes the middle row. */
function taking(start: number, ...players: PlayerRow[]): Frame[] {
  const waiting = Array.from({ length: 121 }, (_, i) => frame(start + i, [2, 2], ...players))
  return [...waiting, frame(start + 121, [2, 3], ...players)]
}

function timelineOf(frames: Frame[]) {
  const tracker = new ActiveTracker()
  frames.forEach((each) => tracker.feed(each))
  return tracker.timeline()
}

/** Moves are pairs of the allies' lead and the seconds it lasted. */
function gauge(owner: Owner, ...moves: [number, number][]): Gauge {
  const result = new Gauge(owner)
  for (const [lead, seconds] of moves) {
    for (let i = 0; i < seconds; i++) result.feed(lead, 1)
  }
  return result
}

describe('the gauge of a point', () => {
  it('fills in two minutes however big the lead', () => {
    expect(gauge('none', [1, 120]).error('allies')).toBe(0)
    expect(gauge('none', [30, 90]).error('allies')).toBe(30)
  })

  it('pauses while the sides are even', () => {
    expect(gauge('axis', [2, 60], [0, 300], [2, 60]).error('allies')).toBe(0)
  })

  it('drains at the same pace when the lead changes', () => {
    expect(gauge('axis', [3, 80], [-1, 30], [1, 70]).error('allies')).toBe(0)
  })

  it('goes back to the previous owner, or to nobody, once drained', () => {
    expect(gauge('axis', [3, 80], [-1, 200]).error()).toBe(0)
    expect(gauge('none', [3, 80], [-1, 200]).error('axis')).toBe(0)
  })

  it('counts against the point when it is full and nobody takes the row', () => {
    expect(gauge('axis', [1, 160], [-1, 500]).error()).toBe(40)
  })
})

describe('active points', () => {
  it('are known for the whole match after a capture', () => {
    const timeline = timelineOf(taking(0, on(second, 'axis'), on(first, 'allies')))
    expect(timeline.at(200_000)).toEqual([null, null, second.id, null, null])
    expect(timeline.at(0)).toEqual(timeline.at(200_000))
  })

  it('stay unknown when two points were held alike, or none', () => {
    const even = [on(second, 'axis'), on(third, 'axis'), on(third, 'axis')]
    expect(timelineOf(taking(0, ...even)).at(0)).toEqual(UNKNOWN)
    expect(timelineOf(taking(0)).at(0)).toEqual(UNKNOWN)
  })

  it('count players in the squares around a point for a third', () => {
    const near = [1, 2, 3].map(() => beside(second, 'allies'))
    const inside = on(second, 'axis')
    expect(timelineOf(taking(0, inside, ...near)).at(0)).toEqual(UNKNOWN)
    expect(timelineOf(taking(0, inside, ...near.slice(1))).at(0)[2]).toBe(second.id)
  })

  it('are found by ruling out points held for long without a capture', () => {
    const crowd = [on(first, 'allies'), on(third, 'axis')]
    const frames = Array.from({ length: 180 }, (_, i) => frame(i, [2, 2], ...crowd))
    expect(timelineOf(frames.slice(0, 120)).at(0)).toEqual(UNKNOWN)
    expect(timelineOf(frames).at(0)[2]).toBe(second.id)
  })

  it('count only the zone in Offensive, where a capture takes a minute', () => {
    const map = 'lakebalaton_offensiverus_day'
    const [taken, crowded] = findLayer(map)!.layout.sectors[4]
    const players = [on(taken, 'allies'), beside(crowded, 'allies'), beside(crowded, 'allies')]
    const at = (seconds: number, score: number): Frame => ({
      t: seconds * 1000,
      session: { map, allied_score: score, axis_score: 0 } as SessionRow,
      players,
    })
    const frames = [...Array.from({ length: 61 }, (_, i) => at(i, 0)), at(61, 1)]
    expect(timelineOf(frames).at(0)[4]).toBe(taken.id)
  })

  it('start over with a new match on the same map', () => {
    const timeline = timelineOf([
      ...taking(0, on(first, 'axis')),
      ...taking(200, on(third, 'axis')),
    ])
    expect(timeline.at(200_000)[2]).toBe(third.id)
    expect(timeline.at(199_000)[2]).toBe(first.id)
  })
})
