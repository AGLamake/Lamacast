import { DEATH_MS, type FadingDeath, type Side } from '../map/scene'
import type { KillLine } from '../panels/feed'
import type { Frame } from '../recording'
import { markersBetween } from './interpolate'
import { markersOf } from './scene'

/** A kill put on the map: where the victim fell and where the shot came from. */
export interface Death {
  t: number
  side: Side
  x: number
  y: number
  /** Null when the killer was not on the map any more. */
  from: { x: number; y: number } | null
}

/** The kills that happened between two frames; a victim without a place on the map is left out. */
export function deathsBetween(kills: readonly KillLine[], before: Frame, after: Frame): Death[] {
  if (before.session.map !== after.session.map) return []
  return kills.flatMap(({ t, killer, victim }) => {
    if (t <= before.t || t > after.t) return []
    // Whoever is gone by the next frame still has their place in the one before.
    const markers = [...markersBetween(before, after, t), ...markersOf(before)]
    const placeOf = (id: string) => markers.find((marker) => marker.id === id)
    const fell = placeOf(victim.id)
    if (!fell) return []
    const shooter = killer.id === victim.id ? undefined : placeOf(killer.id)
    const from = shooter ? { x: shooter.x, y: shooter.y } : null
    return [{ t, side: victim.side, x: fell.x, y: fell.y, from }]
  })
}

/** Every death of a recording, in time order. */
export async function findDeaths(
  kills: readonly KillLine[],
  frames: AsyncIterable<Frame>,
): Promise<Death[]> {
  const deaths: Death[] = []
  let before: Frame | null = null
  let next = 0
  for await (const after of frames) {
    const first = next
    while (next < kills.length && kills[next].t <= after.t) next++
    if (before && next > first)
      deaths.push(...deathsBetween(kills.slice(first, next), before, after))
    before = after
  }
  return deaths
}

/**
 * The deaths still fading at `time`. Watching started at `since`, so what happened before a seek
 * is not shown; at a higher `speed` a death covers more of the match but fades just as slowly.
 */
export function fadingAt(
  deaths: readonly Death[],
  time: number,
  since = 0,
  speed = 1,
): FadingDeath[] {
  return deaths.flatMap(({ t, side, x, y, from }) => {
    const age = (time - t) / speed
    return t >= since && age >= 0 && age < DEATH_MS ? [{ side, x, y, from, age }] : []
  })
}
