import {
  type Camera,
  WORLD_LIMIT,
  centeredCamera,
  fitScale,
  limit,
  panBy,
  toScreen,
  toWorld,
  zoomAt,
  zoomLevel,
} from './camera'

const viewport = { width: 1000, height: 800 }

describe('camera', () => {
  it('fits the whole map in the smaller side and looks at the middle', () => {
    const camera = centeredCamera(viewport)
    expect(camera).toEqual({ x: 0, y: 0, scale: 800 / 200_000 })
    expect(toScreen(camera, viewport, 0, 0)).toEqual([500, 400])
    expect(toScreen(camera, viewport, -WORLD_LIMIT, -WORLD_LIMIT)).toEqual([100, 0])
  })

  it('converts to the screen and back', () => {
    const camera: Camera = { x: 12_000, y: -30_000, scale: 0.01 }
    const [sx, sy] = toScreen(camera, viewport, 5000, 7000)
    const [wx, wy] = toWorld(camera, viewport, sx, sy)
    expect(wx).toBeCloseTo(5000)
    expect(wy).toBeCloseTo(7000)
  })

  it('zooms around the point under the cursor', () => {
    const camera = centeredCamera(viewport)
    const before = toWorld(camera, viewport, 700, 200)
    const zoomed = zoomAt(camera, viewport, 700, 200, 4)
    expect(zoomed.scale).toBeCloseTo(camera.scale * 4)
    const after = toWorld(zoomed, viewport, 700, 200)
    expect(after[0]).toBeCloseTo(before[0])
    expect(after[1]).toBeCloseTo(before[1])
  })

  it('does not zoom out past the map or in without end', () => {
    const camera = centeredCamera(viewport)
    expect(zoomAt(camera, viewport, 500, 400, 0.01).scale).toBeCloseTo(fitScale(viewport) * 0.8)
    expect(zoomLevel(zoomAt(camera, viewport, 500, 400, 1e6), viewport)).toBeCloseTo(24)
  })

  it('drags the map with the hand', () => {
    const camera: Camera = { x: 0, y: 0, scale: 0.01 }
    const moved = panBy(camera, viewport, 100, -50)
    expect(moved.x).toBeCloseTo(-10_000)
    expect(moved.y).toBeCloseTo(5000)
  })

  it('keeps the centre on the map', () => {
    const far = limit({ x: 5e6, y: -5e6, scale: 0.01 }, viewport)
    expect([far.x, far.y]).toEqual([WORLD_LIMIT, -WORLD_LIMIT])
  })
})
