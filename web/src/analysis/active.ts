import { type Layer, type Objective, findLayer, findMap } from '../catalog'
import type { Frame, PlayerRow, SessionRow } from '../recording'
import { type Owner, type Territory, territoryOf } from './territory'

/**
 * Which of the three points of a row is in play, guessed by playing out the capture of each.
 *
 * The server lists every point a row may have, not the one chosen for the match. A capture takes
 * some time of being stronger on the point, so a `Gauge` runs on every point of a contested row.
 * When the row changes hands, the gauge of the active point must have just filled up; a gauge that
 * fills while the row stays put is not on the active point. The point that is off by the fewest
 * seconds is the one. The choice lasts the whole match: `ActiveTimeline.at(t)` gives it from the
 * first second. This mirrors `lamacast.analysis.active`.
 */

const ROWS = 5
const CAPTURE = 120 // seconds to take a point in Warfare
// In Offensive only the zone counts. One player alone needs a minute there; whether more
// players are faster is not known.
const OFFENSIVE_CAPTURE = 60
const DOUBT = 60 // the most seconds one fight can count against a point
const MARGIN = 20 // the best point is ahead of the others by this many seconds
const MAX_STEP = 2 // a gap in the recording does not move the gauges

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

/** The capture of one point: the stronger side fills it, the other drains it at the same pace. */
export class Gauge {
  private side: Owner = 'none'
  private seconds = 0
  private excess = 0 // how long it stayed full without the row changing hands

  constructor(
    private readonly owner: Owner,
    private readonly length = CAPTURE,
  ) {}

  /** Moves by `step` seconds; `lead` is the allies' strength minus the axis'. */
  feed(lead: number, step: number): void {
    if (lead === 0) return
    const stronger = lead > 0 ? 'allies' : 'axis'
    if (this.seconds === 0) this.side = stronger
    if (this.side === this.owner) return
    this.seconds =
      stronger === this.side
        ? Math.min(this.seconds + step, this.length + DOUBT)
        : Math.max(this.seconds - step, 0)
    this.excess = Math.max(this.excess, this.seconds - this.length)
  }

  /** Seconds this point is off, given who took the row, if anyone did. */
  error(taker: Owner = 'none'): number {
    if (taker === 'none') return this.excess
    const filled = this.side === taker ? this.seconds : 0
    return Math.min(Math.max(this.excess, Math.abs(this.length - filled)), DOUBT)
  }
}

type Errors = ReadonlyMap<string, number>
type Gauges = ReadonlyMap<string, Gauge>

/** Collects active points from frames fed in time order; read them with `timeline()`. */
export class ActiveTracker {
  private matches: { start: number; errors: Errors[] }[] = []
  private previous: Frame | null = null
  private gauges = new Map<number, Gauges>()

  feed(frame: Frame): void {
    const layer = findLayer(frame.session.map)
    let previous = this.previous
    this.previous = frame
    if (previous === null || restarted(previous, frame, layer)) {
      for (const row of [...this.gauges.keys()]) this.settle(row)
      this.matches.push({ start: frame.t, errors: Array.from({ length: ROWS }, () => new Map()) })
      previous = null
    }
    if (!layer || !picksPoints(layer)) return
    const map = findMap(layer.map)
    const state = territoryOf(layer, map, frame.session)
    if (previous) this.follow(territoryOf(layer, map, previous.session), state)
    const step = previous ? Math.min((frame.t - previous.t) / 1000, MAX_STEP) : 0
    const warfare = layer.mode === 'warfare'
    const length = warfare ? CAPTURE : OFFENSIVE_CAPTURE
    for (const row of state.contested) {
      const points = layer.layout.sectors[row]
      const gauges =
        this.gauges.get(row) ??
        new Map(points.map((p) => [p.id, new Gauge(state.owners[row], length)]))
      this.gauges.set(row, gauges)
      for (const point of points)
        gauges.get(point.id)?.feed(captureLead(point, frame.players, warfare), step)
    }
  }

  /** What is known so far, the fights still going on included. */
  timeline(): ActiveTimeline {
    const last = this.matches.length - 1
    return new ActiveTimeline(
      this.matches.map(({ start, errors }, i) => ({
        start,
        points: errors.map((each, row) =>
          closest(i === last ? added(each, this.gauges.get(row)) : each),
        ),
      })),
    )
  }

  /** Closes the fights that ended between two frames. */
  private follow(before: Territory, after: Territory): void {
    const changed = after.owners.flatMap((owner, row) =>
      owner === before.owners[row] ? [] : [row],
    )
    // A gap in the recording: nobody saw how the rows were taken.
    if (changed.length > 1) this.gauges.clear()
    for (const row of [...this.gauges.keys()]) {
      if (changed.includes(row)) this.settle(row, after.owners[row])
      else if (!after.contested.includes(row)) this.settle(row)
    }
  }

  private settle(row: number, taker?: Owner): void {
    const { errors } = this.matches[this.matches.length - 1]
    errors[row] = added(errors[row], this.gauges.get(row), taker)
    this.gauges.delete(row)
  }
}

function added(errors: Errors, gauges: Gauges | undefined, taker?: Owner): Errors {
  if (!gauges) return errors
  return new Map([...gauges].map(([id, g]) => [id, (errors.get(id) ?? 0) + g.error(taker)]))
}

/** The point with the smallest error, if the others are clearly further off. */
function closest(errors: Errors): string | null {
  const ranked = [...errors].sort(([, a], [, b]) => a - b)
  if (!ranked.length) return null
  const [[best, error], second] = ranked
  return (second?.[1] ?? Infinity) - error >= MARGIN ? best : null
}

/**
 * How far the allies are ahead in capture strength; below zero the axis are. Without `squares`
 * only the players inside the zone count.
 */
function captureLead(point: Objective, players: readonly PlayerRow[], squares: boolean): number {
  let lead = 0
  for (const { pos, side } of players) {
    if (!pos || (side !== 'allies' && side !== 'axis')) continue
    const strength = inZone(pos, point)
      ? IN_ZONE
      : squares && inSquares(pos, point)
        ? IN_SQUARES
        : 0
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
