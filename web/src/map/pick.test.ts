import { centerOn, centeredCamera, toScreen } from './camera'
import { nearestTo } from './pick'
import { marker } from './testing'

const viewport = { width: 1000, height: 1000 }
const camera = centeredCamera(viewport)

describe('nearestTo', () => {
  const markers = [marker({ id: 'a', x: 0, y: 0 }), marker({ id: 'b', x: 20_000, y: 0 })]

  it('finds the player under the pointer', () => {
    const [x, y] = toScreen(camera, viewport, 20_000, 0)
    expect(nearestTo(markers, camera, viewport, x + 3, y - 2, 14)?.id).toBe('b')
  })

  it('takes the nearest when several are in reach', () => {
    const crowd = [marker({ id: 'far', x: 1000 }), marker({ id: 'near', x: 300 })]
    expect(nearestTo(crowd, camera, viewport, 500, 500, 14)?.id).toBe('near')
  })

  it('finds nobody away from the players', () => {
    expect(nearestTo(markers, camera, viewport, 500, 800, 14)).toBeNull()
    expect(nearestTo([], camera, viewport, 500, 500, 14)).toBeNull()
  })
})

describe('centerOn', () => {
  it('puts the point in the middle of the screen and zooms in', () => {
    const view = centerOn(camera, viewport, 30_000, -20_000, 6)
    expect(toScreen(view, viewport, 30_000, -20_000)).toEqual([500, 500])
    expect(view.scale).toBeCloseTo(camera.scale * 6)
  })

  it('does not zoom out from a closer view', () => {
    const close = { ...camera, scale: camera.scale * 12 }
    expect(centerOn(close, viewport, 0, 0, 6).scale).toBe(close.scale)
  })

  it('keeps the view on the map', () => {
    const view = centerOn(camera, viewport, 99_000, 99_000, 6)
    expect(view.x).toBeLessThanOrEqual(100_000)
    expect(view.y).toBeLessThanOrEqual(100_000)
  })
})
