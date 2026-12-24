import { type Layer, type Objective, findLayer, findMap } from '../catalog'
import type { Frame, PlayerRow, SessionRow } from '../recording'
import { type Owner, territoryOf } from './territory'

/**
 * Which of the three points of a row is in play, guessed from who stood on them at a capture.
 *
 * The server lists every point a row may have, not the one chosen for the match. A capture takes
 * about two minutes of being stronger on the active point, so when a row changes hands, every point
 * of it scores the new owner's lead in strength summed over that time. The scores of all captures
 * of the row add up, and the best point is the active one. The choice lasts the whole match:
 * `ActiveTimeline.at(t)` gives it from the first second. This mirrors `lamacast.analysis.active`.
 */

const ROWS = 5
const WINDOW = 120_000 // ms, how long a capture takes
const MARGIN = 90 // the best point wins by this much: one player in the zone for half a minute
const MAX_STEP = 2 // a gap in the recording does not count as a lead

const IN_ZONE = 3 // what a player adds to a capture from inside the zone
const IN_SQUARES = 1 // and from the four squares around it
const BLOCK = 40_000 // side of these four squares, cm
const MAP_EDGE = 100_000 // the grid runs from -1 km to 1 km

/** Id of the active point of each row in coordinate order, null where it is not known. */
export type ActivePoints = readonly (string | null)[]

export const UNKNOWN: ActivePoints = Array<null>(ROWS).fill(null)

/** Whether a row of this layer has one active point out of several; elsewhere all are in play. */
export function picksPoints(layer: Layer): boolean {
  return layer.mode === 'warfare' || layer.mode === 'offensive'
}

interface Match {
  start: number
  points: ActivePoints
}

/** The active points of every match in a recording; the same answers for any order of asking. */
export class ActiveTimeline {
  constructor(private readonly matches: readonly Match[]) {}

  at(t: number): ActivePoints {
    return this.matches.findLast((match) => match.start <= t)?.points ?? UNKNOWN
  }
}

export async function buildActiveTimeline(frames: AsyncIterable<Frame>): Promise<ActiveTimeline> {
  const tracker = new ActiveTracker()
  for await (const frame of frames) tracker.feed(frame)
  return tracker.timeline()
}

/** The allies' lead on each contested point, times the seconds it lasted. */
interface Moment {
  t: number
  leads: Map<string, number>
}

/** Collects active points from frames fed in time order; read them with `timeline()`. */
export class ActiveTracker {
  private matches: { start: number; scores: Map<string, number>[] }[] = []
  private previous: Frame | null = null
  private recent: Moment[] = []

  feed(frame: Frame): void {
    const layer = findLayer(frame.session.map)
    let previous = this.previous
    this.previous = frame
    if (previous === null || restarted(previous, frame, layer)) {
      const scores = Array.from({ length: ROWS }, () => new Map<string, number>())
      this.matches.push({ start: frame.t, scores })
      this.recent = []
      previous = null
    }
    if (!layer || !picksPoints(layer)) return
    const map = findMap(layer.map)
    const { owners, contested } = territoryOf(layer, map, frame.session)
    if (previous) {
      const before = territoryOf(layer, map, previous.session).owners
      const changed = owners.flatMap((owner, row) => (owner === before[row] ? [] : [row]))
      if (changed.length === 1) this.capture(layer, changed[0], owners[changed[0]], frame.t)
      if (changed.length) this.recent = [] // the next capture starts from nothing
    }
    const seconds = previous ? Math.min((frame.t - previous.t) / 1000, MAX_STEP) : 0
    const candidates = contested.flatMap((row) => layer.layout.sectors[row])
    this.recent.push({
      t: frame.t,
      leads: new Map(candidates.map((p) => [p.id, captureLead(p, frame.players) * seconds])),
    })
    while (this.recent[0].t < frame.t - WINDOW) this.recent.shift()
  }

  timeline(): ActiveTimeline {
    return new ActiveTimeline(
      this.matches.map(({ start, scores }) => ({ start, points: scores.map(winner) })),
    )
  }

  private capture(layer: Layer, row: number, side: Owner, t: number): void {
    if (side === 'none') return
    const sign = side === 'allies' ? 1 : -1
    const scores = this.matches[this.matches.length - 1].scores[row]
    const moments = this.recent.filter((moment) => moment.t >= t - WINDOW)
    for (const { id } of layer.layout.sectors[row]) {
      const lead = moments.reduce((sum, moment) => sum + (moment.leads.get(id) ?? 0), 0)
      scores.set(id, (scores.get(id) ?? 0) + sign * lead)
    }
  }
}

/** The point clearly ahead of the others and of zero, if there is one. */
function winner(scores: Map<string, number>): string | null {
  const ranked = [...scores].sort(([, a], [, b]) => b - a)
  if (!ranked.length) return null
  const [[best, top], second] = ranked
  return top - Math.max(0, second?.[1] ?? 0) >= MARGIN ? best : null
}

/** How far the allies are ahead in capture strength; below zero the axis are. */
function captureLead(point: Objective, players: readonly PlayerRow[]): number {
  let lead = 0
  for (const { pos, side } of players) {
    if (!pos || (side !== 'allies' && side !== 'axis')) continue
    const strength = inZone(pos, point) ? IN_ZONE : inSquares(pos, point) ? IN_SQUARES : 0
    lead += side === 'allies' ? strength : -strength
  }
  return lead
}

/** The hard zone is a sphere around the point. */
function inZone(pos: readonly number[], point: Objective): boolean {
  const [dx, dy, dz] = [pos[0] - point.pos[0], pos[1] - point.pos[1], pos[2] - point.pos[2]]
  return dx * dx + dy * dy + dz * dz <= point.radius * point.radius
}

/** The four squares of the grid that belong to the point. */
function inSquares(pos: readonly number[], point: Objective): boolean {
  return block(pos[0]) === block(point.pos[0]) && block(pos[1]) === block(point.pos[1])
}

function block(coordinate: number): number {
  return Math.floor((coordinate + MAP_EDGE) / BLOCK)
}

/** Another map, a clock set back, or a score that only a new match can bring. */
function restarted(before: Frame, after: Frame, layer: Layer | undefined): boolean {
  if (after.t < before.t || before.session.map !== after.session.map) return true
  return layer !== undefined && progress(layer, after.session) < progress(layer, before.session)
}

/** A number that never falls during a match: rows held by anyone, or taken by the attacker. */
function progress(layer: Layer, session: SessionRow): number {
  if (layer.mode !== 'offensive') return session.allied_score + session.axis_score
  return layer.attacker === 'allies' ? session.allied_score : session.axis_score
}
