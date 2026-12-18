export const SPEEDS = [1, 2, 4, 8, 16, 32] as const

/** A browser that comes back to a hidden tab reports one long frame; it must not jump the replay. */
const MAX_STEP_MS = 250

export interface Step {
  time: number
  ended: boolean
}

/** Where the replay is `elapsed` real milliseconds later, at `speed` times the real pace. */
export function advance(time: number, elapsed: number, speed: number, duration: number): Step {
  const next = time + Math.min(Math.max(elapsed, 0), MAX_STEP_MS) * speed
  return next >= duration ? { time: duration, ended: true } : { time: next, ended: false }
}
