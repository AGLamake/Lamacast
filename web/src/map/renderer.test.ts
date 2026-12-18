import { MODES, layersOf, objectivesOf } from '../catalog'
import { centeredCamera, zoomAt } from './camera'
import { drawMap } from './renderer'
import { EMPTY_SCENE, type Scene } from './scene'
import { RecordingCtx } from './testing'

const viewport = { width: 1000, height: 1000 }

function scene(over: Partial<Scene>): Scene {
  return { ...EMPTY_SCENE, ...over }
}

describe('drawMap', () => {
  it.each(MODES)('draws every point of a %s layer', (mode) => {
    for (const layer of layersOf(mode)) {
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, centeredCamera(viewport), scene({ layer }))
      expect(ctx.arcs, layer.id).toHaveLength(objectivesOf(layer).length)
    }
  })

  it('draws the points in the right place and size', () => {
    const layer = layersOf('skirmish')[0]
    const [point] = objectivesOf(layer)
    const ctx = new RecordingCtx()
    const camera = centeredCamera(viewport)
    drawMap(ctx, viewport, camera, scene({ layer }))
    expect(ctx.arcs[0].x).toBeCloseTo(500 + point.pos[0] * camera.scale)
    expect(ctx.arcs[0].y).toBeCloseTo(500 + point.pos[1] * camera.scale)
    expect(ctx.arcs[0].r).toBeCloseTo(point.radius * camera.scale)
  })

  it('draws no points without a layer, and clears the frame first', () => {
    const ctx = new RecordingCtx()
    drawMap(ctx, viewport, centeredCamera(viewport), EMPTY_SCENE)
    expect(ctx.arcs).toEqual([])
    expect(ctx.clears).toBe(1)
  })

  it('puts the picture over the whole map', () => {
    const ctx = new RecordingCtx()
    const image = {} as CanvasImageSource
    drawMap(ctx, viewport, centeredCamera(viewport), scene({ image }))
    expect(ctx.images).toEqual([{ x: 0, y: 0, w: 1000, h: 1000 }])
  })

  it('draws a player marker for each player on the screen and skips those outside', () => {
    const ctx = new RecordingCtx()
    const markers = [
      { id: '1', x: 0, y: 0, side: 'allies' as const },
      { id: '2', x: 1000, y: 1000, side: 'axis' as const },
      { id: '3', x: 90_000, y: 90_000, side: 'none' as const },
    ]
    const zoomed = zoomAt(centeredCamera(viewport), viewport, 500, 500, 20)
    drawMap(ctx, viewport, zoomed, scene({ markers }))
    expect(ctx.arcs).toHaveLength(2)
  })

  it('shows cell and point names only when zoomed in', () => {
    const layer = layersOf('warfare')[0]
    const far = new RecordingCtx()
    drawMap(far, viewport, centeredCamera(viewport), scene({ layer }))
    expect(far.texts).toEqual([])
    const near = new RecordingCtx()
    drawMap(
      near,
      viewport,
      zoomAt(centeredCamera(viewport), viewport, 500, 500, 3),
      scene({ layer }),
    )
    expect(near.texts).toContain('A3')
    expect(near.texts).toContain(objectivesOf(layer)[0].name)
  })

  it('swaps the playable band of the grid on vertical maps', () => {
    const horizontal = new RecordingCtx()
    const vertical = new RecordingCtx()
    const camera = zoomAt(centeredCamera(viewport), viewport, 500, 500, 3)
    drawMap(horizontal, viewport, camera, scene({ orientation: 'horizontal' }))
    drawMap(vertical, viewport, camera, scene({ orientation: 'vertical' }))
    expect(horizontal.texts).toContain('A3')
    expect(vertical.texts).toContain('C1')
    expect(vertical.texts).not.toContain('A3')
  })

  it('draws a hundred players in a fraction of a frame', () => {
    const markers = Array.from({ length: 100 }, (_, i) => ({
      id: String(i),
      x: i * 1000 - 50_000,
      y: i * 700 - 35_000,
      side: i % 2 ? ('allies' as const) : ('axis' as const),
    }))
    const layer = layersOf('warfare')[0]
    const ctx = new RecordingCtx()
    const started = performance.now()
    for (let i = 0; i < 200; i++)
      drawMap(ctx, viewport, centeredCamera(viewport), scene({ layer, markers }))
    expect((performance.now() - started) / 200).toBeLessThan(2)
  })
})
