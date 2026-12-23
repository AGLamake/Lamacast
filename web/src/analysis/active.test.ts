import { type Objective, findLayer } from '../catalog'
import type { Frame, PlayerRow, SessionRow } from '../recording'
import { ActiveTracker, UNKNOWN } from './active'

const LAYER = 'kharkov_warfare'
const [first, second, third] = findLayer(LAYER)!.layout.sectors[2]

const on = (point: Objective, side: string) => ({ side, pos: point.pos }) as PlayerRow

function frame(seconds: number, score: [number, number], ...players: PlayerRow[]): Frame {
  const session = { map: LAYER, allied_score: score[0], axis_score: score[1] } as SessionRow
  return { t: seconds * 1000, session, players }
}

/** The players stand still for 40 seconds until the axis takes the middle row. */
function taking(start: number, ...players: PlayerRow[]): Frame[] {
  const waiting = Array.from({ length: 40 }, (_, i) => frame(start + i, [2, 2], ...players))
  return [...waiting, frame(start + 40, [2, 3], ...players)]
}

function timelineOf(frames: Frame[]) {
  const tracker = new ActiveTracker()
  frames.forEach((each) => tracker.feed(each))
  return tracker.timeline()
}

describe('active points', () => {
  it('are known for the whole match after a capture', () => {
    const timeline = timelineOf(taking(0, on(second, 'axis'), on(first, 'allies')))
    expect(timeline.at(90_000)).toEqual([null, null, second.id, null, null])
    expect(timeline.at(0)).toEqual(timeline.at(90_000))
  })

  it('stay unknown when the new owner led on two points, or on none', () => {
    const crowd = [on(second, 'axis'), on(second, 'axis'), on(second, 'axis'), on(third, 'axis')]
    expect(timelineOf(taking(0, ...crowd)).at(0)).toEqual(UNKNOWN)
    expect(timelineOf(taking(0)).at(0)).toEqual(UNKNOWN)
  })

  it('start over with a new match on the same map', () => {
    const timeline = timelineOf([
      ...taking(0, on(first, 'axis')),
      ...taking(100, on(third, 'axis')),
    ])
    expect(timeline.at(100_000)[2]).toBe(third.id)
    expect(timeline.at(99_000)[2]).toBe(first.id)
  })

  it('stay unknown when two captures of a row disagree', () => {
    const held = Array.from({ length: 40 }, (_, i) => frame(41 + i, [2, 3], on(third, 'allies')))
    const frames = [
      ...taking(0, on(first, 'axis')),
      ...held,
      frame(81, [3, 2], on(third, 'allies')),
    ]
    expect(timelineOf(frames).at(0)).toEqual(UNKNOWN)
  })
})
