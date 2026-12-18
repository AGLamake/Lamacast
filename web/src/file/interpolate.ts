import type { Marker } from '../map/scene'
import type { Frame } from '../recording'
import { markersOf } from './scene'

/** A player who moved further than this between two frames did not walk: they respawned. */
const MAX_WALK = 30_000

function lerp(a: number, b: number, fraction: number): number {
  return Math.round(a + (b - a) * fraction)
}

/**
 * Where everyone is at time `t` between two frames, so markers glide instead of jumping.
 * Someone who is off the map in either frame stays out; a respawn jump is not smoothed.
 */
export function markersBetween(before: Frame, after: Frame, t: number): Marker[] {
  const span = after.t - before.t
  const fraction = span > 0 ? Math.min(Math.max((t - before.t) / span, 0), 1) : 0
  const later = new Map(markersOf(after).map((marker) => [marker.id, marker]))
  return markersOf(before).flatMap((start) => {
    const end = later.get(start.id)
    if (!end) return []
    if (Math.abs(end.x - start.x) > MAX_WALK || Math.abs(end.y - start.y) > MAX_WALK) return [start]
    return [{ ...start, x: lerp(start.x, end.x, fraction), y: lerp(start.y, end.y, fraction) }]
  })
}
