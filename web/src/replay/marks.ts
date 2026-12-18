import type { Frame } from '../recording'
import type { KillLine } from '../panels/feed'

export interface KillBin {
  /** Time of the first kill in the bin: where a click on it goes. */
  t: number
  count: number
  teamKills: number
}

/** Kills grouped into `bins` equal slices of the match, so a long match still fits the scale. */
export function binKills(kills: readonly KillLine[], duration: number, bins: number): KillBin[] {
  const found = new Map<number, KillBin>()
  for (const kill of kills) {
    const index = duration > 0 ? Math.min(bins - 1, Math.floor((kill.t / duration) * bins)) : 0
    const bin = found.get(index) ?? { t: kill.t, count: 0, teamKills: 0 }
    bin.count++
    if (kill.teamKill) bin.teamKills++
    found.set(index, bin)
  }
  return [...found.entries()].sort(([a], [b]) => a - b).map(([, bin]) => bin)
}

export interface ScoreMark {
  t: number
  allies: number
  axis: number
  /** The side whose score went up; none when it only dropped. */
  gained: 'allies' | 'axis' | 'none'
}

/** Modes where the score counts held points, so a change of it is a point taken. */
const POINT_MODES = new Set(['warfare', 'offensive'])

/** The moments the score changed in Warfare and Offensive, which is when a point was taken. */
export async function scoreMarks(frames: AsyncIterable<Frame>): Promise<ScoreMark[]> {
  const marks: ScoreMark[] = []
  let previous: Frame | null = null
  for await (const frame of frames) {
    const { allied_score: allies, axis_score: axis, map, mode } = frame.session
    if (previous && previous.session.map === map && POINT_MODES.has(mode)) {
      const before = previous.session
      if (before.allied_score !== allies || before.axis_score !== axis) {
        const gained =
          allies > before.allied_score ? 'allies' : axis > before.axis_score ? 'axis' : 'none'
        marks.push({ t: frame.t, allies, axis, gained })
      }
    }
    previous = frame
  }
  return marks
}
