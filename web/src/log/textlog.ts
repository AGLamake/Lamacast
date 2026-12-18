import type { Frame, RecordedEvent, RecordingReader } from '../recording'
import { DERIVED_TYPES, deriveEvents } from './derive'

const KIND_WIDTH = 20
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

type Row = Record<string, unknown>
interface Ref {
  id: string
  name: string
  side: string
}

const text = (value: unknown): string => String(value ?? '')
const capital = (word: string) => word.charAt(0).toUpperCase() + word.slice(1)
const sideName = (side: unknown) => capital(text(side))
const who = (ref: Ref) => `${ref.name} (${sideName(ref.side)}/${ref.id})`
const plain = (ref: Ref) => `${ref.name} (${ref.id})`
/** A reason or a log line may span several lines; the log keeps one event to a line. */
const oneLine = (value: unknown) => text(value).replace(/\s*[\r\n]+\s*/g, ' ')
const unitName = (unit: unknown) => text(unit) || 'None'
const pad = (value: number) => String(value).padStart(2, '0')

/** The time column: `19:04:42 - Sun, Nov 29`, in the zone `offsetMinutes` east of UTC. */
export function stamp(millis: number, offsetMinutes: number): string {
  const d = new Date(Math.floor(millis / 1000) * 1000 + offsetMinutes * 60_000)
  const clock = `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}`
  return `${clock} - ${WEEKDAYS[d.getUTCDay()]}, ${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}`
}

/** The type column and the text of a line; `ids` finds who the log names without an id. */
export function describe(event: RecordedEvent, ids: Map<string, string>): [string, string] {
  const e = event as Row & RecordedEvent
  const named = (name: string) => (ids.has(name) ? `${name} (${ids.get(name)})` : name)
  const player = e.player as Ref
  switch (e.type) {
    case 'kill': {
      const [by, to] = [e.by as Ref, e.to as Ref]
      if (by.id === to.id) return ['SUICIDE', who(by)]
      return [e.team_kill ? 'TEAM KILL' : 'KILL', `${who(by)} -> ${who(to)} with ${text(e.weapon)}`]
    }
    case 'chat': {
      const unit = e.channel === 'unit' && e.unit ? `[${text(e.unit)}]` : ''
      return [
        `CHAT[${sideName(player.side)}]${unit}`,
        `${player.name}: ${text(e.text)} (${player.id})`,
      ]
    }
    case 'connect':
      return ['CONNECTED', plain(player)]
    case 'disconnect':
      return ['DISCONNECTED', plain(player)]
    case 'team_switch':
      return ['TEAM SWITCHED', `${named(text(e.name))}: ${sideName(e.old)} -> ${sideName(e.new)}`]
    case 'admin_cam':
      return e.entered
        ? ['CAMERA ENTERED', `${who(player)} entered admin cam`]
        : ['CAMERA EXITED', `${who(player)} exited admin cam`]
    case 'kick':
      return ['KICK', `${text(e.name)} has been kicked. [${oneLine(e.reason)}]`]
    case 'ban':
      return ['BAN', `${text(e.name)} has been banned. [${oneLine(e.reason)}]`]
    case 'match_start':
      return ['MATCH STARTED', `MATCH START ${text(e.map)} ${capital(text(e.mode))}`]
    case 'match_end':
      return [
        'MATCH ENDED',
        `MATCH ENDED \`${text(e.map)}\` ALLIED (${text(e.allied_score)} - ${text(e.axis_score)}) AXIS`,
      ]
    case 'role_change':
      return ['ROLE CHANGED', `${who(player)} changed role: ${text(e.old)} -> ${text(e.new)}`]
    case 'unit_switch':
      return ['UNIT SWITCHED', `${who(player)}: ${unitName(e.old)} -> ${unitName(e.new)}`]
    case 'unit_created':
      return ['UNIT CREATED', `Unit ${text(e.unit)} created on team ${sideName(e.side)}`]
    case 'unit_disbanded':
      return ['UNIT DISBANDED', `Unit ${text(e.unit)} disbanded on team ${sideName(e.side)}`]
    case 'level_up':
      return ['LEVELUP', `${plain(player)} leveled up: ${text(e.old)} -> ${text(e.new)}`]
    case 'player_score': {
      const s = e.score as Record<string, number>
      const columns = `${s.combat} C, ${s.offense} O, ${s.defense} D, ${s.support} S`
      return [
        'PLAYER SCORE',
        `${plain(player)}: ${columns} (KD: ${text(e.kills)}/${text(e.deaths)})`,
      ]
    }
    case 'objective': {
      const score = `ALLIED (${text(e.allied_score)} - ${text(e.axis_score)}) AXIS`
      return ['OBJECTIVE CAPTURED', `${sideName(e.side)} captured an objective: ${score}`]
    }
    case 'warmup_end':
      return ['WARMUP ENDED', 'WARMUP ENDED']
    default:
      return ['LOG', oneLine(e.text)]
  }
}

export function renderLine(
  event: RecordedEvent,
  started: number,
  offsetMinutes: number,
  ids: Map<string, string>,
): string {
  const [kind, body] = describe(event, ids)
  const millis = event.at ?? started + event.t
  return `${stamp(millis, offsetMinutes)}\t${kind.padEnd(KIND_WIDTH)}\t${body}`
}

/** The events of a recording; one made before they were stored gets them from its frames. */
export async function eventsWithDerived(reader: RecordingReader): Promise<RecordedEvent[]> {
  const events = await reader.events()
  if (events.some((event) => DERIVED_TYPES.has(event.type))) return events
  const found: RecordedEvent[] = []
  let previous: Frame | null = null
  for await (const frame of reader.frames()) {
    found.push(...deriveEvents(previous, frame))
    previous = frame
  }
  return [...events, ...found].sort((a, b) => a.t - b.t)
}

async function idsOf(
  reader: RecordingReader,
  events: RecordedEvent[],
): Promise<Map<string, string>> {
  const needed = new Set(
    events.filter((e) => ['team_switch', 'kick', 'ban'].includes(e.type)).map((e) => text(e.name)),
  )
  const found = new Map<string, string>()
  if (needed.size === 0) return found
  for await (const frame of reader.frames()) {
    for (const p of frame.players) if (needed.has(p.name)) found.set(p.name, p.id)
    if (found.size === needed.size) break
  }
  return found
}

/** Every line of the recording's log, oldest first, led by a line saying where it came from. */
export async function renderLog(reader: RecordingReader, offsetMinutes: number): Promise<string[]> {
  const started = reader.header.started
  const when = (event: RecordedEvent) => event.at ?? started + event.t
  // The server's clock is exact to the second; the recording clock only says when we polled.
  const events = (await eventsWithDerived(reader)).sort((a, b) => when(a) - when(b))
  const ids = await idsOf(reader, events)
  return [
    '-- Exported from a Lamacast recording',
    ...events.map((event) => renderLine(event, started, offsetMinutes, ids)),
  ]
}
