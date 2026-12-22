import { type Camera, type Viewport, toScreen } from './camera'

/** The thing on the map nearest to a screen point, if one is within `reach` pixels of it. */
export function nearestTo<T extends { x: number; y: number }>(
  things: readonly T[],
  camera: Camera,
  viewport: Viewport,
  sx: number,
  sy: number,
  reach: number,
): T | null {
  let best: T | null = null
  let bestDistance = reach * reach
  for (const thing of things) {
    const [x, y] = toScreen(camera, viewport, thing.x, thing.y)
    const distance = (x - sx) ** 2 + (y - sy) ** 2
    if (distance <= bestDistance) {
      best = thing
      bestDistance = distance
    }
  }
  return best
}
