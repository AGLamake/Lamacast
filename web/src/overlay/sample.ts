/** A made up match for the preview of an overlay, sent the way a server sends one. */

import { findLayer } from '../catalog'
import { PROTOCOL_VERSION } from '../live/stream'

const LAYER = 'foy_warfare'
const NOW = 600_000
const NAMES = ['Miller', 'Weber', 'Carter', 'Becker', 'Hayes', 'Vogel', 'Brooks', 'Krause']
const WEAPONS = ['M1 GARAND', 'KARABINER 98K', 'M1A1 THOMPSON', 'MG42', 'MK2 GRENADE', 'MP40']
const ROLES = ['Officer', 'Rifleman', 'Medic', 'Support', 'AutomaticRifleman', 'AntiTank']

type Side = 'allies' | 'axis'

/** The middle point of each row, from the Allied end of the map (its south) to the Axis one. */
function rows(): [number, number][] {
  const middles = findLayer(LAYER)!.layout.sectors.map((row): [number, number] => {
    const [x, y] = row[Math.floor(row.length / 2)].pos
    return [x, y]
  })
  return middles.reverse()
}

function player(side: Side, unit: string, role: string, at: [number, number], number: number) {
  return {
    id: `${side}-${number}`,
    name: NAMES[number % NAMES.length],
    side,
    unit,
    role,
    pos: [at[0], at[1], 0],
  }
}

/** Two squads of infantry around the points each side holds and a tank behind them. */
function team(side: Side) {
  const own = side === 'allies' ? rows() : rows().reverse()
  const squads = [own[2], own[1]].flatMap(([x, y], squad) =>
    ROLES.map((role, index) =>
      player(
        side,
        ['able', 'baker'][squad],
        role,
        [x + ((index % 3) - 1) * 4000, y + (side === 'allies' ? 1 : -1) * (6000 + index * 1500)],
        squad * ROLES.length + index,
      ),
    ),
  )
  const [x, y] = own[1]
  const crew = ['TankCommander', 'Crewman'].map((role, index) =>
    player(side, 'charlie', role, [x + 15000, y], 2 * ROLES.length + index),
  )
  return [...squads, ...crew]
}

function spawn(side: Side, kind: 'garrison' | 'outpost', row: number, dx: number) {
  const [x, y] = rows()[row]
  return { x: x + dx, y, side, kind, last_seen: NOW, count: 3 }
}

/** As many kills as the longest feed shows, all of them just now. */
function kills() {
  return Array.from({ length: 30 }, (_, index) => {
    const by: Side = index % 2 ? 'axis' : 'allies'
    const to: Side = index % 2 ? 'allies' : 'axis'
    const who = (side: Side, number: number) => ({
      id: `${side}-${number}`,
      name: NAMES[number % NAMES.length],
      side,
    })
    return {
      type: 'kill',
      t: NOW,
      by: who(by, index),
      to: who(to, index + 3),
      weapon: WEAPONS[index % WEAPONS.length],
      team_kill: false,
    }
  })
}

function messages() {
  const frame = {
    t: NOW,
    session: { map: LAYER, mode: 'warfare', allied_score: 3, axis_score: 2, morale: null },
    players: [...team('allies'), ...team('axis')],
  }
  const spawns = [
    spawn('allies', 'garrison', 1, -20000),
    spawn('allies', 'outpost', 2, -9000),
    spawn('axis', 'garrison', 3, 20000),
    spawn('axis', 'outpost', 2, 9000),
  ]
  return [
    { type: 'hello', protocol: PROTOCOL_VERSION, source: 'replay' },
    { type: 'snapshot', frame, events: kills(), spawns },
  ]
}

/** Stands in for the socket of an overlay. */
export function sampleSocket(): WebSocket {
  const socket = {
    onmessage: null as ((event: { data: string }) => void) | null,
    onclose: null,
    close: () => clearTimeout(timer),
  }
  const timer = setTimeout(() => {
    for (const message of messages()) socket.onmessage?.({ data: JSON.stringify(message) })
  })
  return socket as unknown as WebSocket
}
