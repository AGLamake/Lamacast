import { RecordingError } from './errors'

/** Layout of a block: a gzip member whose extra field says how long it is and when it starts. */
const GZIP_MAGIC = [0x1f, 0x8b, 0x08, 0x04]
const EXTRA_START = 10
const PREFIX = 24
const TRAILER = 8
export const MIN_BLOCK = PREFIX + TRAILER
const MAX_PLAIN = 16 * 1024 * 1024

export interface BlockInfo {
  offset: number
  size: number
  /** Start time of the block in ms. */
  t: number
}

/** Read the start of a block; null if these bytes are not one of ours. */
export function parsePrefix(prefix: Uint8Array, offset: number): BlockInfo | null {
  if (prefix.length < PREFIX || GZIP_MAGIC.some((byte, i) => prefix[i] !== byte)) return null
  const view = new DataView(prefix.buffer, prefix.byteOffset, prefix.byteLength)
  const field = String.fromCharCode(prefix[EXTRA_START + 2], prefix[EXTRA_START + 3])
  if (view.getUint16(EXTRA_START, true) !== 12 || field !== 'LC') return null
  if (view.getUint16(EXTRA_START + 4, true) !== 8) return null
  return {
    offset,
    size: view.getUint32(EXTRA_START + 6, true),
    t: view.getUint32(EXTRA_START + 10, true),
  }
}

/** Find every whole block by reading only their first bytes; stops at the first bad one. */
export async function scanBlocks(file: Blob): Promise<BlockInfo[]> {
  const blocks: BlockInfo[] = []
  let offset = 0
  while (offset + MIN_BLOCK <= file.size) {
    const prefix = new Uint8Array(await file.slice(offset, offset + PREFIX).arrayBuffer())
    const info = parsePrefix(prefix, offset)
    if (info === null || info.size < MIN_BLOCK || offset + info.size > file.size) break
    blocks.push(info)
    offset += info.size
  }
  return blocks
}

/** The text lines of one block; the gzip trailer (CRC and length) is checked by the browser. */
export async function readBlock(file: Blob, info: BlockInfo): Promise<string[]> {
  const bytes = file.slice(info.offset, info.offset + info.size)
  const stream = bytes.stream().pipeThrough(new DecompressionStream('gzip'))
  const reader = stream.getReader()
  const parts: Uint8Array[] = []
  let total = 0
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      total += value.length
      if (total > MAX_PLAIN) throw new RecordingError('a block is too large')
      parts.push(value)
    }
  } catch (error) {
    if (error instanceof RecordingError) throw error
    throw new RecordingError('a block is damaged')
  } finally {
    await reader.cancel().catch(() => undefined)
  }
  const plain = new Uint8Array(total)
  let at = 0
  for (const part of parts) {
    plain.set(part, at)
    at += part.length
  }
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(plain).split('\n').filter(Boolean)
  } catch {
    throw new RecordingError('a block is not text')
  }
}
