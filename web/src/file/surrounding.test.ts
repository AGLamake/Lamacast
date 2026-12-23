// @vitest-environment node
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { RecordingReader } from '../recording'
import { covers, surrounding } from './surrounding'

const LCAST = resolve(dirname(fileURLToPath(import.meta.url)), '../../../tests/fixtures/lcast')
const all = async (reader: RecordingReader) => {
  const frames = []
  for await (const frame of reader.frames()) frames.push(frame)
  return frames
}
const open = async () =>
  RecordingReader.open(new Uint8Array(readFileSync(resolve(LCAST, 'warfare.lcast'))))

describe('surrounding', () => {
  it('moves on to the next frame as time passes, also with the unpacked chunks kept', async () => {
    const reader = await open()
    const times = (await all(reader)).map((f) => f.t)
    let pair = await surrounding(reader, 0)
    const seen = [pair!.before.t]
    for (let t = 0; t <= times[times.length - 1]; t += 250) {
      if (!covers(pair!, t)) {
        pair = await surrounding(reader, t)
        seen.push(pair!.before.t)
      }
    }
    expect(seen).toEqual(times)
  })

  it('has a frame strictly after the first one', async () => {
    const pair = await surrounding(await open(), 0)
    expect(pair!.after.t).toBeGreaterThan(pair!.before.t)
  })

  it('holds before the first frame, when the recording starts late', async () => {
    const reader = await open()
    const [first, second] = (await all(reader)).slice(1)
    const late = {
      frameAt: async () => first,
      framesFrom: async function* () {
        yield* [first, second]
      },
    } as unknown as RecordingReader
    const pair = await surrounding(late, 0)
    expect(pair!.before).toBe(first)
    expect(covers(pair!, 0)).toBe(true)
    expect(covers(pair!, first.t)).toBe(true)
    expect(covers(pair!, second.t)).toBe(false)
  })

  it('ends on the last frame', async () => {
    const reader = await open()
    const last = (await all(reader)).at(-1)!
    const pair = await surrounding(reader, last.t + 5000)
    expect(pair!.before).toBe(pair!.after)
    expect(covers(pair!, last.t + 5000)).toBe(true)
  })
})
