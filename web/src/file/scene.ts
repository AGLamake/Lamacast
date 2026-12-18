import { findLayer, findMap } from '../catalog'
import type { Marker, Scene, Side } from '../map/scene'
import type { Frame } from '../recording'

function sideOf(value: string): Side {
  return value === 'allies' || value === 'axis' ? value : 'none'
}

/** Players on the map in a frame; those off the map (dead, deploying) are left out. */
export function markersOf(frame: Frame): Marker[] {
  return frame.players.flatMap((player) =>
    player.pos
      ? [{ id: player.id, x: player.pos[0], y: player.pos[1], side: sideOf(player.side) }]
      : [],
  )
}

/** The scene for a frame: the layer the session reports, its map, and the players. */
export function sceneOf(frame: Frame | null, image: CanvasImageSource | null): Scene {
  const layer = frame ? (findLayer(frame.session.map) ?? null) : null
  const map = layer ? findMap(layer.map) : undefined
  return {
    layer,
    orientation: map?.orientation ?? 'horizontal',
    image,
    markers: frame ? markersOf(frame) : [],
  }
}
