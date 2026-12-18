import { type BlockInfo, readBlock, scanBlocks } from './blocks'
import { FrameDecoder } from './deltas'
import { RecordingError, RecordingVersionError } from './errors'
import { EVENT_TYPES, type Frame, type Header, type Json, type RecordedEvent } from './types'

/** The newest format version this reader understands. */
export const FORMAT_VERSION = 1

const UNPACKED_KEPT = 4

function parseRows(lines: string[]): Json[] {
  const rows: Json[] = []
  for (const line of lines) {
    try {
      const row: unknown = JSON.parse(line)
      if (typeof row === 'object' && row !== null && !Array.isArray(row)) rows.push(row as Json)
    } catch {
      // a line that is not JSON is left out, as in the Python reader
    }
  }
  return rows
}

/**
 * A recording opened from a Blob or File. Opening reads only the block headers, so the whole
 * file never has to be loaded; seeking unpacks the one chunk that holds the moment.
 */
export class RecordingReader {
  private constructor(
    private readonly file: Blob,
    readonly header: Header,
    private readonly chunks: BlockInfo[],
    /** False when the recording was cut off before its end row. */
    readonly complete: boolean,
  ) {}

  private readonly unpacked = new Map<number, Frame[]>()

  static async open(source: Blob | ArrayBuffer | Uint8Array): Promise<RecordingReader> {
    const file = source instanceof Blob ? source : new Blob([source as BlobPart])
    const blocks = await scanBlocks(file)
    if (blocks.length === 0) throw new RecordingError('not a Lamacast recording')
    const header = await RecordingReader.readHeader(file, blocks[0])
    const rest = blocks.slice(1)
    const ended = rest.length > 0 && (await RecordingReader.hasEndRow(file, rest[rest.length - 1]))
    return new RecordingReader(file, header, ended ? rest.slice(0, -1) : rest, ended)
  }

  private static async readHeader(file: Blob, info: BlockInfo): Promise<Header> {
    const [row] = parseRows(await readBlock(file, info))
    if (row?.k !== 'head' || row.format !== 'lcast')
      throw new RecordingError('not a Lamacast recording')
    if (typeof row.version !== 'number') throw new RecordingError('the recording has no version')
    if (row.version > FORMAT_VERSION) {
      throw new RecordingVersionError('this recording is newer than Lamacast: please update')
    }
    return row as unknown as Header
  }

  private static async hasEndRow(file: Blob, info: BlockInfo): Promise<boolean> {
    try {
      return parseRows(await readBlock(file, info))[0]?.k === 'end'
    } catch {
      return false
    }
  }

  /** The time of the last frame in ms; 0 for a recording without frames. */
  async duration(): Promise<number> {
    for (let i = this.chunks.length - 1; i >= 0; i--) {
      const frames = await this.framesOf(i)
      if (frames.length > 0) return frames[frames.length - 1].t
    }
    return 0
  }

  /** The last frame at or before `t`, or the first one if `t` is before the start. */
  async frameAt(t: number): Promise<Frame | null> {
    for await (const frame of this.framesFrom(t)) return frame
    return null
  }

  /** Frames from the one at or before `t` to the end, one chunk unpacked at a time. */
  async *framesFrom(t = 0): AsyncGenerator<Frame> {
    let first = true
    for (let i = this.chunkAt(t); i < this.chunks.length; i++) {
      let frames = await this.framesOf(i)
      if (first) {
        const before = frames.filter((frame) => frame.t <= t)
        if (before.length > 0)
          frames = [before[before.length - 1], ...frames.filter((f) => f.t > t)]
        first = frames.length === 0
      }
      yield* frames
    }
  }

  async *frames(): AsyncGenerator<Frame> {
    yield* this.framesFrom(0)
  }

  /** Every event, oldest first: they sit in whichever chunk was open when they arrived. */
  async events(): Promise<RecordedEvent[]> {
    const found: RecordedEvent[] = []
    for (let i = 0; i < this.chunks.length; i++) {
      for (const row of await this.rowsOf(i)) {
        if (row.k === 'event' && EVENT_TYPES.has(row.type as string) && typeof row.t === 'number') {
          const event = { ...row }
          delete event.k
          found.push(event as unknown as RecordedEvent)
        }
      }
    }
    return found.sort((a, b) => a.t - b.t)
  }

  /** Index of the chunk that starts at or before `t`. */
  private chunkAt(t: number): number {
    let found = 0
    this.chunks.forEach((chunk, i) => {
      if (chunk.t <= t) found = i
    })
    return found
  }

  private async rowsOf(index: number): Promise<Json[]> {
    try {
      return parseRows(await readBlock(this.file, this.chunks[index]))
    } catch (error) {
      if (error instanceof RecordingError) return []
      throw error
    }
  }

  /** The frames of a chunk; the few used last are kept, so playing through one chunk unpacks it once. */
  private async framesOf(index: number): Promise<Frame[]> {
    const kept = this.unpacked.get(index)
    if (kept) return kept
    const frames = await this.unpack(index)
    this.unpacked.set(index, frames)
    if (this.unpacked.size > UNPACKED_KEPT) this.unpacked.delete(this.unpacked.keys().next().value!)
    return frames
  }

  private async unpack(index: number): Promise<Frame[]> {
    const decoder = new FrameDecoder(this.header.scale)
    const frames: Frame[] = []
    for (const row of await this.rowsOf(index)) {
      if (row.k !== 'key' && row.k !== 'frame') continue
      try {
        frames.push(decoder.apply(row))
      } catch {
        break // the rest of this chunk cannot be trusted
      }
    }
    return frames
  }
}
