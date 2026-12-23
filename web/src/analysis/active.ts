import { type Layer, type Objective, findLayer, findMap } from '../catalog'
import type { Frame, PlayerRow, SessionRow } from '../recording'
import { type Owner, territoryOf } from './territory'

/**
 * Which of the three points of a row is in play, guessed from who stood on them at a capture.
 *
 * The server lists every point a row may have, not the one chosen for the match. When a row
 * changes hands, the side that took it must have outnumbered the other on the active point just
 * before, so the row's point is the only one where it did. The choice lasts the whole match:
 * `ActiveTimeline.at(t)` gives it from the first second. This mirrors `lamacast.analysis.active`.
 */

const ROWS = 5
const WINDOW = 30_000 // ms before a capture that tell who took the point
const TAKEN = 20 // seconds of the window the new owner leads on the point it takes
const RIVAL = 15 // a lead this long on another point of the row leaves it open which one was taken
const MAX_STEP = 2 // a gap in the recording does not count as a lead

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

/** Who led on each contested point, and for how many seconds. */
interface Moment {
  t: number
  seconds: number
  leaders: Map<string, Owner>
}

/** Collects active points from frames fed in time order; read them with `timeline()`. */
export class ActiveTracker {
  private matches: { start: number; taken: Set<string>[] }[] = []
  private previous: Frame | null = null
  private recent: Moment[] = []

  feed(frame: Frame): void {
    const layer = findLayer(frame.session.map)
    let previous = this.previous
    this.previous = frame
    if (previous === null || restarted(previous, frame, layer)) {
      const taken = Array.from({ length: ROWS }, () => new Set<string>())
      this.matches.push({ start: frame.t, taken })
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
    }
    const candidates = contested.flatMap((row) => layer.layout.sectors[row])
    this.recent.push({
      t: frame.t,
      seconds: previous ? Math.min((frame.t - previous.t) / 1000, MAX_STEP) : 0,
      leaders: new Map(candidates.map((point) => [point.id, leaderAt(point, frame.players)])),
    })
    while (this.recent[0].t < frame.t - WINDOW) this.recent.shift()
  }

  timeline(): ActiveTimeline {
    // A row whose captures point at different places stays unknown.
    const point = (ids: Set<string>) => (ids.size === 1 ? [...ids][0] : null)
    return new ActiveTimeline(
      this.matches.map(({ start, taken }) => ({ start, points: taken.map(point) })),
    )
  }

  private capture(layer: Layer, row: number, side: Owner, t: number): void {
    if (side === 'none') return
    const led = (point: Objective) =>
      this.recent
        .filter((moment) => moment.t >= t - WINDOW && moment.leaders.get(point.id) === side)
        .reduce((sum, moment) => sum + moment.seconds, 0)
    const rivals = layer.layout.sectors[row].filter((point) => led(point) >= RIVAL)
    if (rivals.length === 1 && led(rivals[0]) >= TAKEN) {
      this.matches[this.matches.length - 1].taken[row].add(rivals[0].id)
    }
  }
}

/** The side with more people inside the hard zone, a sphere around the point. */
function leaderAt(point: Objective, players: readonly PlayerRow[]): Owner {
  let lead = 0
  for (const { pos, side } of players) {
    if (!pos) continue
    const [dx, dy, dz] = [pos[0] - point.pos[0], pos[1] - point.pos[1], pos[2] - point.pos[2]]
    if (dx * dx + dy * dy + dz * dz > point.radius * point.radius) continue
    if (side === 'allies') lead++
    else if (side === 'axis') lead--
  }
  return lead > 0 ? 'allies' : lead < 0 ? 'axis' : 'none'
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
