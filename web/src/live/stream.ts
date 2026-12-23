import { type ActivePoints, UNKNOWN } from '../analysis/active'
import type { PlayerSide, Spawn } from '../analysis/spawns'
import { type Death, deathsBetween } from '../file/deaths'
import { killsOf } from '../panels/feed'
import type { Frame, RecordedEvent } from '../recording'
import type { Json } from '../recording/types'

/** The version of docs/protocol.md this interface speaks. */
export const PROTOCOL_VERSION = 1

export type Source = 'live' | 'replay'
/** What the server cuts out of the stream; `admin` is all of it. */
export type StreamView = 'admin' | 'public' | 'team'
export type Status = 'connecting' | 'streaming' | 'ended' | 'lost' | 'version'

/** What the view holds of a stream: the last two frames, the events and the spawn points. */
export interface StreamState {
  status: Status
  source: Source | null
  view: StreamView | null
  before: Frame | null
  latest: Frame | null
  /** When the latest frame arrived, in `performance.now()` milliseconds. */
  arrived: number
  /** Milliseconds between the arrival of the frame before and the latest one; 0 if unknown. */
  gap: number
  events: RecordedEvent[]
  /** Deaths seen since the snapshot; what came with it has no frames to place it by. */
  deaths: Death[]
  spawns: Spawn[]
  activePoints: ActivePoints
  reason: string | null
}

export const INITIAL: StreamState = {
  status: 'connecting',
  source: null,
  view: null,
  before: null,
  latest: null,
  arrived: 0,
  gap: 0,
  events: [],
  deaths: [],
  spawns: [],
  activePoints: UNKNOWN,
  reason: null,
}

/** An older server does not say, so nothing is taken to have been cut. */
function viewOf(value: unknown): StreamView {
  return value === 'public' || value === 'team' ? value : 'admin'
}

function spawnOf(row: Json): Spawn[] {
  const { x, y, side, kind, last_seen, count } = row
  if (side !== 'allies' && side !== 'axis') return []
  if (kind !== 'garrison' && kind !== 'outpost') return []
  return [
    {
      x: Number(x),
      y: Number(y),
      side: side as PlayerSide,
      kind,
      lastSeen: Number(last_seen),
      count: Number(count),
    },
  ]
}

function spawnsOf(value: unknown): Spawn[] {
  return Array.isArray(value) ? (value as Json[]).flatMap(spawnOf) : []
}

/** An older server does not send them. */
function activeOf(value: unknown): ActivePoints {
  return Array.isArray(value) ? (value as ActivePoints) : UNKNOWN
}

/** The state after one message of the server; `now` is when it arrived. */
export function receive(state: StreamState, message: Json, now: number): StreamState {
  if (state.status === 'version') return state
  switch (message.type) {
    case 'hello':
      if (message.protocol !== PROTOCOL_VERSION) return { ...state, status: 'version' }
      return {
        ...state,
        status: 'streaming',
        source: message.source === 'replay' ? 'replay' : 'live',
        view: viewOf(message.view),
      }
    case 'snapshot': {
      const frame = message.frame as Frame
      return {
        ...state,
        before: frame,
        latest: frame,
        arrived: now,
        gap: 0,
        events: message.events as RecordedEvent[],
        deaths: [],
        spawns: spawnsOf(message.spawns),
        activePoints: activeOf(message.active_points),
      }
    }
    case 'update': {
      const frame = message.frame as Frame
      const before = state.latest ?? frame
      const events = message.events as RecordedEvent[]
      return {
        ...state,
        before,
        latest: frame,
        arrived: now,
        gap: state.latest ? now - state.arrived : 0,
        events: [...state.events, ...events],
        deaths: [...state.deaths, ...deathsBetween(killsOf(events), before, frame)],
        spawns: spawnsOf(message.spawns),
        activePoints: activeOf(message.active_points),
      }
    }
    case 'end':
      return { ...state, status: 'ended', reason: String(message.reason) }
    default:
      return state // a newer server may send kinds this version does not know
  }
}

/** The connection closed; without an `end` first, the stream was lost. */
export function closed(state: StreamState): StreamState {
  return state.status === 'streaming' || state.status === 'connecting'
    ? { ...state, status: 'lost' }
    : state
}

/**
 * The moment the map shows. It runs one frame behind the latest, so players glide from the frame
 * before to the latest one, taking as long as the latest took to arrive: a replay sent four times
 * faster glides four times faster.
 */
export function shownTime(state: StreamState, now: number): number {
  const { before, latest } = state
  if (!before || !latest) return 0
  const span = latest.t - before.t
  const gap = state.gap > 0 ? state.gap : span
  const fraction = gap > 0 ? Math.min(Math.max((now - state.arrived) / gap, 0), 1) : 1
  return before.t + span * fraction
}

/**
 * The stream address the page was opened with: `?stream=<ws address>`, or `?live` for the
 * server that served the page. A token travels in the fragment (`#token=`), which never reaches
 * a server log, and is put into the address as the server expects it.
 */
export function streamUrl(
  location: Pick<Location, 'search' | 'hash' | 'href' | 'host' | 'protocol'>,
): URL | null {
  const params = new URLSearchParams(location.search)
  let url: URL
  try {
    if (params.get('stream')) url = new URL(params.get('stream')!, location.href)
    else if (params.has('live'))
      url = new URL(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/stream`)
    else return null
  } catch {
    return null
  }
  if (url.protocol !== 'ws:' && url.protocol !== 'wss:') return null
  const token = new URLSearchParams(location.hash.replace(/^#/, '')).get('token')
  if (token) url.searchParams.set('token', token)
  return url
}
