import type { RecordedEvent } from '../recording'

export type Side = 'allies' | 'axis' | 'none'

export interface Who {
  id: string
  name: string
  side: Side
}

export interface KillLine {
  t: number
  killer: Who
  victim: Who
  weapon: string
  teamKill: boolean
}

export type Channel = 'team' | 'unit'

export interface ChatLine {
  t: number
  player: Who
  channel: Channel
  text: string
}

export type AdminAction = 'camEntered' | 'camLeft' | 'kick' | 'ban'

/** What the admins did, shown among the messages. */
export interface AdminLine {
  t: number
  player: Who
  channel: 'admin'
  action: AdminAction
  reason: string
}

function who(value: unknown): Who | null {
  if (typeof value !== 'object' || value === null) return null
  const { id, name, side } = value as Record<string, unknown>
  if (typeof id !== 'string' || typeof name !== 'string') return null
  return { id, name, side: side === 'allies' || side === 'axis' ? side : 'none' }
}

/** The kills of a recording, in time order; a line that does not read as a kill is left out. */
export function killsOf(events: readonly RecordedEvent[]): KillLine[] {
  return events.flatMap((event) => {
    if (event.type !== 'kill') return []
    const killer = who(event.by)
    const victim = who(event.to)
    if (!killer || !victim || typeof event.weapon !== 'string') return []
    return [
      { t: event.t, killer, victim, weapon: event.weapon, teamKill: event.team_kill === true },
    ]
  })
}

function adminLine(event: RecordedEvent): AdminLine | null {
  const { type, t, name, reason } = event
  if (type === 'admin_cam') {
    const player = who(event.player)
    const action = event.entered ? 'camEntered' : 'camLeft'
    return player && { t, player, channel: 'admin', action, reason: '' }
  }
  if ((type !== 'kick' && type !== 'ban') || typeof name !== 'string') return null
  return {
    t,
    // The log names the player of a kick or a ban but gives no id and no side.
    player: { id: '', name, side: 'none' },
    channel: 'admin',
    action: type,
    reason: typeof reason === 'string' ? reason : '',
  }
}

/** The chat of a recording with admin camera, kicks and bans, in time order. */
export function chatOf(events: readonly RecordedEvent[]): (ChatLine | AdminLine)[] {
  return events.flatMap((event): (ChatLine | AdminLine)[] => {
    if (event.type !== 'chat') {
      const line = adminLine(event)
      return line ? [line] : []
    }
    const player = who(event.player)
    const { channel, text } = event
    if (!player || typeof text !== 'string') return []
    if (channel !== 'team' && channel !== 'unit') return []
    return [{ t: event.t, player, channel, text }]
  })
}

/** The newest `limit` lines that happened by time `t`, oldest first. */
export function lastBefore<T extends { t: number }>(
  lines: readonly T[],
  t: number,
  limit: number,
): T[] {
  let end = lines.length
  while (end > 0 && lines[end - 1].t > t) end--
  return lines.slice(Math.max(0, end - limit), end)
}

/**
 * A key for each line that stays the same while older lines leave the list: its time and its place,
 * counted from the end, among the lines of that moment.
 */
export function lineKeys(lines: readonly { t: number }[]): string[] {
  return lines.map(({ t }, index) => {
    let after = 0
    while (lines[index + after + 1]?.t === t) after++
    return `${t}-${after}`
  })
}
