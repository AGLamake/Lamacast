import type { Frame, PlayerRow, RecordedEvent } from '../recording'

/** Types of the events that the recorder derives itself; a recording that has none is older. */
export const DERIVED_TYPES = new Set([
  'role_change',
  'unit_switch',
  'unit_created',
  'unit_disbanded',
  'level_up',
  'player_score',
  'objective',
])

const POINT_MODES = new Set(['warfare', 'offensive'])

/** Players by id, so that the order never depends on how a frame lists them. */
function byId(players: readonly PlayerRow[]): PlayerRow[] {
  return [...players].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
}

function ref(player: PlayerRow) {
  return { id: player.id, name: player.name, side: player.side }
}

function unitNames(frame: Frame): [string, string][] {
  return frame.players
    .filter((p) => p.unit && p.side !== 'none')
    .map((p) => [p.side, p.unit] as [string, string])
}

function newer(a: [string, string][], b: [string, string][]): [string, string][] {
  const seen = new Set(b.map((pair) => pair.join('\0')))
  const found = new Map(a.map((pair) => [pair.join('\0'), pair]))
  return [...found].filter(([key]) => !seen.has(key)).map(([, pair]) => pair)
}

function ordered(pairs: [string, string][]): [string, string][] {
  const key = (pair: [string, string]) => pair
  return [...pairs].sort((x, y) => {
    const [a, b] = [key(x), key(y)]
    if (a[0] !== b[0]) return a[0] < b[0] ? -1 : 1
    return a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0
  })
}

function scores(players: readonly PlayerRow[], t: number): RecordedEvent[] {
  return byId(players).map((p) => ({
    type: 'player_score',
    t,
    at: null,
    player: ref(p),
    score: {
      combat: p.combat_score,
      offense: p.offense_score,
      defense: p.defense_score,
      support: p.support_score,
    },
    kills: p.kills,
    deaths: p.deaths,
  }))
}

/** What changed between two frames, placed at the time of the later one: the same as in Python. */
export function deriveEvents(previous: Frame | null, frame: Frame): RecordedEvent[] {
  if (!previous) return []
  if (previous.session.map !== frame.session.map) return scores(previous.players, frame.t)
  const events: RecordedEvent[] = []
  const earlier = new Map(previous.players.map((p) => [p.id, p]))
  for (const player of byId(frame.players)) {
    const before = earlier.get(player.id)
    if (!before) continue
    const common = { t: frame.t, at: null, player: ref(player) }
    if (player.role !== before.role && player.role) {
      events.push({ type: 'role_change', ...common, old: before.role, new: player.role })
    }
    if (player.unit !== before.unit) {
      events.push({ type: 'unit_switch', ...common, old: before.unit, new: player.unit })
    }
    if (player.level > before.level && before.level > 0) {
      events.push({ type: 'level_up', ...common, old: before.level, new: player.level })
    }
  }
  const [was, is] = [unitNames(previous), unitNames(frame)]
  for (const [side, unit] of ordered(newer(is, was))) {
    events.push({ type: 'unit_created', t: frame.t, at: null, side, unit })
  }
  for (const [side, unit] of ordered(newer(was, is))) {
    events.push({ type: 'unit_disbanded', t: frame.t, at: null, side, unit })
  }
  events.push(...objective(previous, frame))
  const here = new Set(frame.players.map((p) => p.id))
  events.push(
    ...scores(
      previous.players.filter((p) => !here.has(p.id)),
      frame.t,
    ),
  )
  return events
}

function objective(previous: Frame, frame: Frame): RecordedEvent[] {
  const [before, now] = [previous.session, frame.session]
  if (!POINT_MODES.has(now.mode)) return []
  const side =
    now.allied_score > before.allied_score
      ? 'allies'
      : now.axis_score > before.axis_score
        ? 'axis'
        : null
  if (!side) return [] // a point that only fell back to neutral is not a capture
  return [
    {
      type: 'objective',
      t: frame.t,
      at: null,
      side,
      allied_score: now.allied_score,
      axis_score: now.axis_score,
    },
  ]
}
