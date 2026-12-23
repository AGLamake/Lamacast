import type { ActivePoints } from '../analysis/active'
import type { Spawn } from '../analysis/spawns'
import { detectVehicles, playersInside } from '../analysis/vehicles'
import type { Icons } from '../map/icons'
import type { Colors, FadingDeath, Scene, Visible } from '../map/scene'
import { markersBetween } from './interpolate'
import { sceneOf } from './scene'
import type { Pair } from './surrounding'

export interface Look {
  image: CanvasImageSource | null
  icons: Icons | null
  selected: string | null
  language: string
  spawns: readonly Spawn[]
  activePoints: ActivePoints
  deaths: readonly FadingDeath[]
  visible: Visible
  colors: Colors
}

/** The map at `time` between two frames, the same for a recording and a live stream. */
export function sceneBetween(frames: Pair | null, time: number, look: Look): Scene {
  const frame = frames?.before ?? null
  const vehicles = frame ? detectVehicles(frame.players) : []
  const inside = playersInside(vehicles)
  const moving = frames ? markersBetween(frames.before, frames.after, time) : []
  // The selected player keeps their marker in a vehicle too, so the camera can follow them.
  const markers = look.visible.vehicles
    ? moving.filter((m) => !inside.has(m.id) || m.id === look.selected)
    : moving
  return sceneOf(frame, markers, { ...look, vehicles })
}
