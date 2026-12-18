// @vitest-environment node
import { readFileSync } from 'node:fs'
import { RecordingError, RecordingReader, RecordingVersionError } from './index'

/** The same files and the stream stored beside them that the Python reader is tested with. */
const FIXTURES = new URL('../../../tests/fixtures/lcast/', import.meta.url)

function bytes(name: string): Uint8Array {
  return new Uint8Array(readFileSync(new URL(name, FIXTURES)))
}

function stored(name: string) {
  return JSON.parse(readFileSync(new URL(`${name}.json`, FIXTURES), 'utf-8'))
}

async function collect<T>(items: AsyncIterable<T>): Promise<T[]> {
  const found: T[] = []
  for await (const item of items) found.push(item)
  return found
}

describe.each(['warfare', 'conquest', 'cut', 'damaged'])('the %s recording', (name) => {
  it('gives the same stream as the Python reader', async () => {
    const reader = await RecordingReader.open(bytes(`${name}.lcast`))
    const expected = stored(name)
    expect(reader.header).toEqual(expected.header)
    expect(reader.complete).toBe(expected.complete)
    expect(await reader.duration()).toBe(expected.duration)
    expect(await collect(reader.frames())).toEqual(expected.frames)
    expect(await reader.events()).toEqual(expected.events)
  })
})

describe('seeking', () => {
  it('finds the frame at any second without playing from the start', async () => {
    const reader = await RecordingReader.open(bytes('warfare.lcast'))
    const frames = stored('warfare').frames
    for (const second of [0, 1, 29, 30, 31, 59, 60, 61]) {
      expect(await reader.frameAt(second * 1000)).toEqual(frames[second])
    }
  })

  it('gives the earlier frame between two, and the ends outside the recording', async () => {
    const reader = await RecordingReader.open(bytes('warfare.lcast'))
    expect((await reader.frameAt(4500))?.t).toBe(4000)
    expect((await reader.frameAt(-5))?.t).toBe(0)
    expect((await reader.frameAt(10 ** 9))?.t).toBe(61000)
  })

  it('plays on from a moment to the end', async () => {
    const reader = await RecordingReader.open(bytes('warfare.lcast'))
    const times = (await collect(reader.framesFrom(40_000))).map((frame) => frame.t)
    expect(times[0]).toBe(40_000)
    expect(times[times.length - 1]).toBe(61_000)
    expect(times).toHaveLength(22)
  })

  it('unpacks one chunk for a seek, not the file', async () => {
    const blob = new Blob([bytes('warfare.lcast') as BlobPart])
    const slices: number[] = []
    const original = blob.slice.bind(blob)
    blob.slice = (start?: number, end?: number, type?: string) => {
      slices.push((end ?? blob.size) - (start ?? 0))
      return original(start, end, type)
    }
    const reader = await RecordingReader.open(blob)
    slices.length = 0
    await reader.frameAt(45_000)
    expect(slices).toHaveLength(1)
    expect(slices[0]).toBeLessThan(blob.size / 2)
  })
})

describe('files that are not a good recording', () => {
  it('refuses a newer version with a message to update', async () => {
    await expect(RecordingReader.open(bytes('newer.lcast'))).rejects.toThrow(RecordingVersionError)
    await expect(RecordingReader.open(bytes('newer.lcast'))).rejects.toThrow(/update/)
  })

  it('refuses a foreign file, an empty one and a plain gzip', async () => {
    await expect(RecordingReader.open(bytes('not_lcast.lcast'))).rejects.toThrow(RecordingError)
    await expect(RecordingReader.open(new Uint8Array())).rejects.toThrow(RecordingError)
    const { gzipSync } = await import('node:zlib')
    await expect(RecordingReader.open(gzipSync('{"k":"head"}\n'))).rejects.toThrow(RecordingError)
  })

  it('accepts an ArrayBuffer and a Blob as well as bytes', async () => {
    const raw = bytes('conquest.lcast')
    const fromBuffer = await RecordingReader.open(raw.buffer.slice(0) as ArrayBuffer)
    const fromBlob = await RecordingReader.open(new Blob([raw as BlobPart]))
    expect(fromBuffer.header).toEqual(fromBlob.header)
  })

  it('does not loop on a block that claims zero size', async () => {
    const broken = bytes('conquest.lcast').slice()
    new DataView(broken.buffer).setUint32(16, 0, true)
    await expect(RecordingReader.open(broken)).rejects.toThrow(RecordingError)
  })

  it('refuses a block that unpacks to far too much', async () => {
    const { gzipSync } = await import('node:zlib')
    const head = '{"k":"head","format":"lcast","version":1,"scale":10}\n'
    const first = packBlock(gzipSync(head), 0)
    const bomb = packBlock(gzipSync('x'.repeat(20 * 1024 * 1024)), 0)
    const reader = await RecordingReader.open(concat(first, bomb))
    expect(await collect(reader.frames())).toEqual([])
  })
})

/** Wrap gzip data into a block the way the format wants: gzip header with the LC field. */
function packBlock(gzip: Buffer, t: number): Uint8Array {
  const body = gzip.subarray(10, gzip.length - 8)
  const trailer = gzip.subarray(gzip.length - 8)
  const size = 24 + body.length + 8
  const head = new Uint8Array(24)
  head.set([0x1f, 0x8b, 0x08, 0x04, 0, 0, 0, 0, 0, 0xff, 12, 0, 0x4c, 0x43, 8, 0])
  const view = new DataView(head.buffer)
  view.setUint32(16, size, true)
  view.setUint32(20, t, true)
  return concat(head, body, trailer)
}

function concat(...parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0))
  let at = 0
  for (const part of parts) {
    out.set(part, at)
    at += part.length
  }
  return out
}
