import type { Frame, PlayerRow } from '../recording'

/**
 * Garrisons and outposts, guessed from where players appear after being off the map.
 *
 * The server does not say where spawn points are. A player who was off the map and is now on
 * it has just spawned, so the place is a spawn point of their side. Points are collected over
 * the whole recording, and `SpawnTimeline.at(t)` says what stood on the map at any moment, so
 * seeking never needs the frames in between to be played. This mirrors `lamacast.analysis.spawns`.
 */

const MERGE_DISTANCE = 3000 // cm, spawns closer than this are one point
const CONTACT_DISTANCE = 1000
const OUTPOST_CONTACT = 3 // seconds a lone enemy must stay close to destroy an outpost
const GARRISON_CONTACT = 15
const MAX_STEP = 2 // a gap in the recording does not count as enemy time
const OUTPOST_TAIL = 180_000 // ms a point is still shown after its last use
const GARRISON_TAIL = 420_000
const OUTPOST_BRIDGE = 600_000 // longest silence after which the next spawn is a new point
const GARRISON_BRIDGE = 3_600_000
const REVIVE_WINDOW = 120_000 // a point "destroyed" and used again this soon was never destroyed

export type SpawnKind = 'garrison' | 'outpost'
export type PlayerSide = 'allies' | 'axis'

/** A spawn point as it stands at one moment. */
export interface Spawn {
  x: number
  y: number
  side: PlayerSide
  kind: SpawnKind
  lastSeen: number
  count: number
}

/** The life of one spawn point: where, when it was used and how it ended. */
class SpawnPoint {
  constructor(
    readonly side: PlayerSide,
    readonly x: number,
    readonly y: number,
    readonly garrison: boolean,
    /** Time in ms and squad of the player, oldest first. */
    readonly uses: readonly (readonly [number, string])[],
    readonly ended: number | null,
  ) {}

  /** The point as of time `t`, or null before its first use and after it is gone. */
  at(t: number): Spawn | null {
    const seen = this.uses.filter(([when]) => when <= t)
    if (seen.length === 0 || t >= this.gone()) return null
    return {
      x: this.x,
      y: this.y,
      side: this.side,
      kind: this.garrison ? 'garrison' : 'outpost',
      lastSeen: seen[seen.length - 1][0],
      count: seen.length,
    }
  }

  /** Time from which the point is no longer shown. */
  private gone(): number {
    const faded =
      this.uses[this.uses.length - 1][0] + (this.garrison ? GARRISON_TAIL : OUTPOST_TAIL)
    return this.ended === null ? faded : Math.min(faded, this.ended)
  }
}

/** Every spawn point of a recording; the same answers for any order of asking. */
export class SpawnTimeline {
  constructor(private readonly points: readonly SpawnPoint[]) {}

  at(t: number): Spawn[] {
    return this.points.flatMap((point) => point.at(t) ?? [])
  }
}

export async function buildSpawnTimeline(frames: AsyncIterable<Frame>): Promise<SpawnTimeline> {
  const tracker = new SpawnTracker()
  for await (const frame of frames) tracker.feed(frame)
  return tracker.timeline()
}

interface Placed extends PlayerRow {
  side: PlayerSide
  pos: [number, number, number]
}

/** On the map and on a side: only these spawn, build and destroy things. */
function isPlaced(player: PlayerRow): player is Placed {
  return player.pos !== null && (player.side === 'allies' || player.side === 'axis')
}

class Point {
  garrison = false
  uses: [number, string][] = []
  lastByUnit = new Map<string, number>()
  contact = 0
  ended: number | null = null
  destroyed = false

  constructor(
    readonly side: PlayerSide,
    public x: number,
    public y: number,
  ) {}

  get lastUse(): number {
    return this.uses[this.uses.length - 1][0]
  }

  silenceLimit(): number {
    return this.garrison ? GARRISON_BRIDGE : OUTPOST_BRIDGE
  }

  contactLimit(): number {
    return this.garrison ? GARRISON_CONTACT : OUTPOST_CONTACT
  }

  distanceTo(player: Placed): number {
    return Math.hypot(this.x - player.pos[0], this.y - player.pos[1])
  }

  use(player: Placed, t: number): void {
    const count = this.uses.length + 1
    this.x += (player.pos[0] - this.x) / count
    this.y += (player.pos[1] - this.y) / count
    if (
      player.unit &&
      [...this.lastByUnit].some(([unit, when]) => unit !== player.unit && t - when <= OUTPOST_TAIL)
    ) {
      this.garrison = true
    }
    this.uses.push([t, player.unit])
    if (player.unit) this.lastByUnit.set(player.unit, t)
  }

  freeze(): SpawnPoint {
    return new SpawnPoint(this.side, this.x, this.y, this.garrison, [...this.uses], this.ended)
  }
}

/**
 * Collects spawn points from frames fed in time order; read the result with `timeline()`.
 * A change of map, or time going back, ends every point, so one tracker can follow a
 * recording across maps.
 */
export class SpawnTracker {
  private points: Point[] = []
  private previous: Frame | null = null

  feed(frame: Frame): void {
    const previous = this.previous
    this.previous = frame
    if (previous === null) return
    if (frame.t < previous.t) {
      this.endAll(previous.t) // the clock restarted: a new recording glued on
      return
    }
    if (previous.session.map !== frame.session.map) {
      this.endAll(frame.t)
      return
    }
    const before = new Map(previous.players.map((player) => [player.id, player]))
    // by id, so that the result does not depend on the order the players were listed in
    const arrivals = [...frame.players].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
    for (const player of arrivals) {
      const was = before.get(player.id)
      if (was !== undefined && was.pos === null && isPlaced(player)) this.register(player, frame.t)
    }
    this.checkContact(frame, Math.min((frame.t - previous.t) / 1000, MAX_STEP))
  }

  timeline(): SpawnTimeline {
    return new SpawnTimeline(
      this.points.filter((point) => point.uses.length > 0).map((p) => p.freeze()),
    )
  }

  private register(player: Placed, t: number): void {
    const point = this.join(player, t) ?? this.revive(player, t) ?? this.start(player, t)
    point.use(player, t)
  }

  /** The nearest live point of the player's side that this spawn belongs to. */
  private join(player: Placed, t: number): Point | null {
    return nearest(
      this.points.filter(
        (p) =>
          p.ended === null &&
          p.side === player.side &&
          p.distanceTo(player) <= MERGE_DISTANCE &&
          t - p.lastUse <= p.silenceLimit() &&
          !staleOutpostOfAnotherSquad(p, player, t),
      ),
      player,
    )
  }

  /** A point just judged destroyed that is used again was not destroyed. */
  private revive(player: Placed, t: number): Point | null {
    const point = nearest(
      this.points.filter(
        (p) =>
          p.destroyed &&
          p.ended !== null &&
          t - p.ended <= REVIVE_WINDOW &&
          p.side === player.side &&
          p.distanceTo(player) <= MERGE_DISTANCE,
      ),
      player,
    )
    if (point) {
      point.ended = null
      point.destroyed = false
      point.contact = 0
    }
    return point
  }

  /** A new point; its squad's earlier outpost is gone, a squad has only one. */
  private start(player: Placed, t: number): Point {
    if (player.unit) {
      for (const old of this.points) {
        if (old.ended === null && old.side === player.side && ownOutpost(old, player)) old.ended = t
      }
    }
    const point = new Point(player.side, player.pos[0], player.pos[1])
    this.points.push(point)
    return point
  }

  private checkContact(frame: Frame, step: number): void {
    const grid = playerGrid(frame.players.filter(isPlaced))
    for (const point of this.points) {
      if (point.ended !== null) continue
      if (loneEnemyNear(point, grid)) {
        point.contact += step
        if (point.contact >= point.contactLimit()) {
          point.ended = frame.t
          point.destroyed = true
        }
      } else {
        point.contact = 0
      }
    }
  }

  private endAll(t: number): void {
    for (const point of this.points) if (point.ended === null) point.ended = t
  }
}

function nearest(points: Point[], player: Placed): Point | null {
  let best: Point | null = null
  let bestDistance = Infinity
  for (const point of points) {
    const distance = point.distanceTo(player)
    if (distance < bestDistance) {
      best = point
      bestDistance = distance
    }
  }
  return best
}

function ownOutpost(point: Point, player: Placed): boolean {
  return !point.garrison && point.lastByUnit.size === 1 && point.lastByUnit.has(player.unit)
}

/** An outpost unused for a while is gone, so another squad's spawn there starts afresh. */
function staleOutpostOfAnotherSquad(point: Point, player: Placed, t: number): boolean {
  if (point.garrison || !player.unit || point.lastByUnit.size === 0) return false
  return !point.lastByUnit.has(player.unit) && t - point.lastUse > OUTPOST_TAIL
}

type Grid = Map<string, Placed[]>

const cellKey = (column: number, row: number) => `${column},${row}`

/** Players by map cell, so a point only looks at the few around it. */
function playerGrid(players: Placed[]): Grid {
  const grid: Grid = new Map()
  for (const player of players) {
    const key = cellKey(
      Math.floor(player.pos[0] / CONTACT_DISTANCE),
      Math.floor(player.pos[1] / CONTACT_DISTANCE),
    )
    const cell = grid.get(key)
    if (cell) cell.push(player)
    else grid.set(key, [player])
  }
  return grid
}

/** An enemy within reach and no friend there to defend the point. */
function loneEnemyNear(point: Point, grid: Grid): boolean {
  const column = Math.floor(point.x / CONTACT_DISTANCE)
  const row = Math.floor(point.y / CONTACT_DISTANCE)
  let enemy = false
  for (let dx = -1; dx <= 1; dx++) {
    for (let dy = -1; dy <= 1; dy++) {
      for (const player of grid.get(cellKey(column + dx, row + dy)) ?? []) {
        if (point.distanceTo(player) > CONTACT_DISTANCE) continue
        if (player.side === point.side) return false
        enemy = true
      }
    }
  }
  return enemy
}
