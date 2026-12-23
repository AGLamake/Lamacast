import { findLayer, findMap } from '../catalog'
import { territoryOf } from '../analysis/territory'
import type { ActivePoints } from '../analysis/active'
import type { Spawn } from '../analysis/spawns'
import type { Vehicle } from '../analysis/vehicles'
import type { Icons } from '../map/icons'
import type { Colors, FadingDeath, Marker, Scene, Side, Visible } from '../map/scene'
import type { Frame } from '../recording'

function sideOf(value: string): Side {
  return value === 'allies' || value === 'axis' ? value : 'none'
}

/** Players on the map in a frame; those off the map (dead, deploying) are left out. */
export function markersOf(frame: Frame): Marker[] {
  return frame.players.flatMap((player) =>
    player.pos
      ? [
          {
            id: player.id,
            x: player.pos[0],
            y: player.pos[1],
            side: sideOf(player.side),
            name: player.name,
            role: player.role,
            unit: player.unit,
          },
        ]
      : [],
  )
}

/** What the map shows for a frame: the layer the session reports, its map and the players. */
export function sceneOf(
  frame: Frame | null,
  markers: Marker[],
  look: {
    image: CanvasImageSource | null
    icons: Icons | null
    selected: string | null
    language: string
    spawns: readonly Spawn[]
    activePoints: ActivePoints
    vehicles: readonly Vehicle[]
    deaths: readonly FadingDeath[]
    visible: Visible
    colors: Colors
  },
): Scene {
  const layer = frame ? (findLayer(frame.session.map) ?? null) : null
  const map = layer ? findMap(layer.map) : undefined
  const territory = frame && layer ? territoryOf(layer, map, frame.session) : null
  return { layer, orientation: map?.orientation ?? 'horizontal', territory, markers, ...look }
}
