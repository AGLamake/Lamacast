import type { Ctx } from './renderer'
import type { Marker } from './scene'

/** A drawing context that only writes down what it was asked to draw. */
export class RecordingCtx implements Ctx {
  fillStyle: string | CanvasGradient | CanvasPattern = ''
  strokeStyle: string | CanvasGradient | CanvasPattern = ''
  lineWidth = 1
  font = ''
  textAlign: CanvasTextAlign = 'start'
  textBaseline: CanvasTextBaseline = 'alphabetic'
  globalAlpha = 1
  imageSmoothingQuality: ImageSmoothingQuality = 'low'
  arcs: { x: number; y: number; r: number }[] = []
  texts: string[] = []
  images: { x: number; y: number; w: number; h: number }[] = []
  rects: { x: number; y: number; w: number; h: number; color: string }[] = []
  lines = 0
  strokes: { color: string; alpha: number }[] = []
  fills: string[] = []
  clears = 0
  /** What the picture was cut to. */
  cut: { x: number; y: number; w: number; h: number } | null = null

  save(): void {}
  restore(): void {}
  clearRect(): void {
    this.clears++
  }
  fillRect(x: number, y: number, w: number, h: number): void {
    this.rects.push({ x, y, w, h, color: String(this.fillStyle) })
  }
  beginPath(): void {}
  rect(x: number, y: number, w: number, h: number): void {
    this.cut = { x, y, w, h }
  }
  clip(): void {}
  moveTo(): void {}
  lineTo(): void {
    this.lines++
  }
  arc(x: number, y: number, r: number): void {
    this.arcs.push({ x, y, r })
  }
  stroke(): void {
    this.strokes.push({ color: String(this.strokeStyle), alpha: this.globalAlpha })
  }
  fill(): void {
    this.fills.push(String(this.fillStyle))
  }
  drawImage(_image: CanvasImageSource, x: number, y: number, w: number, h: number): void {
    this.images.push({ x, y, w, h })
  }
  fillText(text: string): void {
    this.texts.push(text)
  }
  strokeText(): void {}
}

/** The recording context each test canvas was given. */
export const canvases = new WeakMap<HTMLCanvasElement, RecordingCtx>()

/** A marker with plausible details; tests override what they care about. */
export function marker(over: Partial<Marker> = {}): Marker {
  return {
    id: '1',
    x: 0,
    y: 0,
    side: 'allies',
    name: 'Player',
    role: 'Rifleman',
    unit: 'ABLE',
    ...over,
  }
}
