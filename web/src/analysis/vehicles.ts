import { findRole } from '../catalog'
import type { PlayerRow } from '../recording'

export type VehicleKind = 'transport' | 'armor' | 'artillery'

/** A guessed vehicle: `crew` holds the ids of the players inside. */
export interface Vehicle {
  side: 'allies' | 'axis'
  unit: string
  x: number
  y: number
  kind: VehicleKind
  crew: string[]
}

/** Two or more squad mates at the same coordinates are in one vehicle. */
export function detectVehicles(players: readonly PlayerRow[]): Vehicle[] {
  const groups = new Map<string, PlayerRow[]>()
  for (const player of players) {
    if (player.pos === null || !player.unit) continue
    if (player.side !== 'allies' && player.side !== 'axis') continue
    const key = `${player.side}|${player.unit}|${player.pos[0]}|${player.pos[1]}`
    const group = groups.get(key)
    if (group) group.push(player)
    else groups.set(key, [player])
  }
  return [...groups.values()]
    .filter((crew) => crew.length >= 2)
    .map((crew) => ({
      side: crew[0].side as 'allies' | 'axis',
      unit: crew[0].unit,
      x: crew[0].pos![0],
      y: crew[0].pos![1],
      kind: kindOf(crew),
      crew: crew.map((player) => player.id),
    }))
}

/** Tank crews make armor, artillery crews make artillery, anything else is transport. */
export function kindOf(crew: readonly PlayerRow[]): VehicleKind {
  const kinds = new Set(crew.map((player) => findRole(player.role)?.kind))
  if (kinds.has('Armor')) return 'armor'
  if (kinds.has('Artillery')) return 'artillery'
  return 'transport'
}

/** Ids of everyone sitting in a vehicle, so the map can draw the vehicle instead. */
export function playersInside(vehicles: readonly Vehicle[]): Set<string> {
  return new Set(vehicles.flatMap((vehicle) => vehicle.crew))
}
