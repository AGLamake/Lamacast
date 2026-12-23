import {
  BufferTarget,
  CanvasSource,
  Mp4OutputFormat,
  Output,
  Quality,
  WebMOutputFormat,
  getFirstEncodableVideoCodec,
} from 'mediabunny'
import { type FilmCtx, SCREEN } from './film'
import { FPS } from './segment'

/** The browser has no video encoder that fits. */
export class UnsupportedError extends Error {}

export interface Video {
  content: Blob
  extension: 'mp4' | 'webm'
}

interface Job {
  /** The height of the picture in pixels; the width follows from it. */
  height: number
  /** The moment to draw on each frame. */
  times: readonly number[]
  draw: (ctx: FilmCtx, time: number) => Promise<void>
  onProgress: (done: number) => void
  signal: AbortSignal
}

/**
 * Draw the frames one by one and pack them into a file as fast as the computer can. H.264 in MP4
 * plays everywhere; a browser that cannot write it makes a WebM.
 */
export async function encodeVideo({
  height,
  times,
  draw,
  onProgress,
  signal,
}: Job): Promise<Video> {
  const canvas = document.createElement('canvas')
  const zoom = height / SCREEN.height
  canvas.width = SCREEN.width * zoom
  canvas.height = height
  const ctx = canvas.getContext('2d')
  const quality = new Quality('high')
  const codec = await getFirstEncodableVideoCodec(['avc', 'vp9', 'vp8'], {
    width: canvas.width,
    height,
    quality,
    frameRate: FPS,
  })
  if (!ctx || !codec) throw new UnsupportedError()
  ctx.scale(zoom, zoom)

  const mp4 = codec === 'avc'
  const target = new BufferTarget()
  const output = new Output({
    format: mp4 ? new Mp4OutputFormat() : new WebMOutputFormat(),
    target,
  })
  const source = new CanvasSource(canvas, { codec, quality })
  output.addVideoTrack(source, { frameRate: FPS })
  try {
    await output.start()
    for (const [i, time] of times.entries()) {
      signal.throwIfAborted()
      await draw(ctx, time)
      await source.add(i / FPS, 1 / FPS)
      onProgress((i + 1) / times.length)
    }
    await output.finalize()
    signal.throwIfAborted()
  } catch (error) {
    await output.cancel()
    throw error
  }
  const extension = mp4 ? 'mp4' : 'webm'
  return { content: new Blob([target.buffer!], { type: `video/${extension}` }), extension }
}
