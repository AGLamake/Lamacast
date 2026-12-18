import '@testing-library/jest-dom/vitest'
import { RecordingCtx, canvases } from './map/testing'

// jsdom has no canvas and no ResizeObserver: give them stand-ins that record what happens.
// Tests that run in plain Node (the recording reader) have neither and need neither.
if (typeof HTMLCanvasElement !== 'undefined') {
  HTMLCanvasElement.prototype.getContext = function getContext(this: HTMLCanvasElement) {
    const ctx = Object.assign(new RecordingCtx(), { setTransform: () => undefined })
    canvases.set(this, ctx)
    return ctx
  } as unknown as HTMLCanvasElement['getContext']

  globalThis.ResizeObserver = class {
    constructor(private readonly callback: () => void) {}
    observe() {
      this.callback()
    }
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver
}
