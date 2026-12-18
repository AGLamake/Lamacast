import { type Camera, type Viewport, toScreen } from './camera'
import type { Marker } from './scene'

/** The marker nearest to a screen point, if one is within `reach` pixels of it. */
export function markerAt(
  markers: readonly Marker[],
  camera: Camera,
  viewport: Viewport,
  sx: number,
  sy: number,
  reach: number,
): Marker | null {
  let best: Marker | null = null
  let bestDistance = reach * reach
  for (const marker of markers) {
    const [x, y] = toScreen(camera, viewport, marker.x, marker.y)
    const distance = (x - sx) ** 2 + (y - sy) ** 2
    if (distance <= bestDistance) {
      best = marker
      bestDistance = distance
    }
  }
  return best
}
