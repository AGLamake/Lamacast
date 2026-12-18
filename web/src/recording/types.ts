/** The recording as plain data, with the field names of the file. */

export type Json = Record<string, unknown>

export interface Header {
  k: 'head'
  format: 'lcast'
  version: number
  scale: number
  started: number
  server: string
  map: string
  app?: string
  game?: string
}

export interface PlayerRow {
  id: string
  name: string
  side: string
  faction: string
  clantag: string
  unit: string
  role: string
  loadout: string
  level: number
  kills: number
  deaths: number
  team_kills: number
  vehicles_destroyed: number
  combat_score: number
  offense_score: number
  defense_score: number
  support_score: number
  /** World centimetres, or null while the player is not on the map. */
  pos: [number, number, number] | null
}

export interface SessionRow {
  server: string
  map: string
  mode: string
  allied_faction: string
  axis_faction: string
  allied_score: number
  axis_score: number
  morale: [number, number, number] | null
  match_time: number
  remaining_time: number
  allied_players: number
  axis_players: number
  max_players: number
  queue: number
  max_queue: number
}

export interface Frame {
  t: number
  session: SessionRow
  players: PlayerRow[]
}

export interface RecordedEvent {
  type: string
  t: number
  at: number | null
  [field: string]: unknown
}

/** Events this version of the format knows; others are skipped, as in the Python reader. */
export const EVENT_TYPES = new Set([
  'kill',
  'chat',
  'connect',
  'disconnect',
  'team_switch',
  'admin_cam',
  'kick',
  'ban',
  'match_start',
  'match_end',
  'role_change',
  'unit_switch',
  'unit_created',
  'unit_disbanded',
  'level_up',
  'player_score',
  'objective',
  'warmup_end',
  'log',
])
