import { bareName } from '../file/save'
import { clock } from '../panels/clock'

export const FPS = 30

/** The finished file is put together in memory, so its length has a limit. */
export const MAX_MINUTES = 10

/** A part of the match, in milliseconds, shown at `speed` times the real pace. */
export interface Segment {
  from: number
  to: number
  speed: number
}

/** Match time typed as h:mm:ss, m:ss or seconds; null when it is not a time. */
export function parseClock(text: string): number | null {
  const match = /^(?:(?:(\d+):)?(\d{1,2}):)?(\d{1,2})$/.exec(text.trim())
  if (!match) return null
  const [hours, minutes, seconds] = match.slice(1).map((part) => Number(part ?? 0))
  return ((hours * 60 + minutes) * 60 + seconds) * 1000
}

/** How long the video of a segment is, in milliseconds. */
export function videoLength({ from, to, speed }: Segment): number {
  return (to - from) / speed
}

/** The moment of the match on each frame of the video. */
export function frameTimes(segment: Segment): number[] {
  const count = Math.max(1, Math.round((videoLength(segment) / 1000) * FPS))
  return Array.from({ length: count }, (_, i) => segment.from + (i * 1000 * segment.speed) / FPS)
}

export type Problem = 'range' | 'tooLong'

/** Why a segment of a match cannot be exported, or null when it can. */
export function problemOf(segment: Segment, duration: number): Problem | null {
  // Written so that a time that did not parse, a NaN, is out of range too.
  if (!(segment.from < segment.to && segment.to <= duration)) return 'range'
  return videoLength(segment) > MAX_MINUTES * 60_000 ? 'tooLong' : null
}

/** The recording's name with the segment in it; Windows allows no colons in a file name. */
export function videoName(recording: string, { from, to }: Segment, extension: string): string {
  const [start, end] = [from, to].map((t) => clock(t).replaceAll(':', '-'))
  return `${bareName(recording)} ${start} - ${end}.${extension}`
}
