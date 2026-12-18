import type { Frame, RecordingReader } from '../recording'

export interface Pair {
  before: Frame
  after: Frame
}

/** The frame at or before `t` and the first one after it (the same one at the end of the match). */
export async function surrounding(reader: RecordingReader, t: number): Promise<Pair | null> {
  const before = await reader.frameAt(t)
  if (!before) return null
  // framesFrom starts with the frame at or before its argument, which would be `before` itself
  for await (const after of reader.framesFrom(before.t + 1))
    if (after.t > before.t) return { before, after }
  return { before, after: before }
}

/** Whether `time` lies between the two frames, or after the last one when they are the same. */
export function covers({ before, after }: Pair, time: number): boolean {
  return time >= before.t && (time < after.t || before === after)
}
