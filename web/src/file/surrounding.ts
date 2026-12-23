import type { Frame, RecordingReader } from '../recording'

export interface Pair {
  before: Frame
  after: Frame
}

/** A pair with the moment it is good from: before the first frame there is nothing earlier to find. */
export interface Surrounding extends Pair {
  from: number
}

/** The frame at or before `t` and the first one after it (the same one at the end of the match). */
export async function surrounding(reader: RecordingReader, t: number): Promise<Surrounding | null> {
  const before = await reader.frameAt(t)
  if (!before) return null
  const from = Math.min(t, before.t)
  // framesFrom starts with the frame at or before its argument, which would be `before` itself
  for await (const after of reader.framesFrom(before.t + 1))
    if (after.t > before.t) return { before, after, from }
  return { before, after: before, from }
}

/** Whether `time` lies between the two frames, or after the last one when they are the same. */
export function covers({ before, after, from }: Surrounding, time: number): boolean {
  return time >= from && (time < after.t || before === after)
}
