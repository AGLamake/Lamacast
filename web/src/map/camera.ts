/** The camera of the tactical map: where it looks and how many screen pixels one world cm takes. */

/** The playable square is 2 km across, centred on the origin. */
export const WORLD_LIMIT = 100_000

export interface Viewport {
  width: number
  height: number
}

export interface Camera {
  /** World point at the centre of the screen. */
  x: number
  y: number
  /** Screen pixels per world centimetre. */
  scale: number
}

const MIN_ZOOM = 0.8
const MAX_ZOOM = 24

/** The scale at which the whole map just fits. */
export function fitScale(viewport: Viewport): number {
  return Math.min(viewport.width, viewport.height) / (2 * WORLD_LIMIT)
}

export function centeredCamera(viewport: Viewport): Camera {
  return { x: 0, y: 0, scale: fitScale(viewport) }
}

export function toScreen(
  camera: Camera,
  viewport: Viewport,
  x: number,
  y: number,
): [number, number] {
  return [
    viewport.width / 2 + (x - camera.x) * camera.scale,
    viewport.height / 2 + (y - camera.y) * camera.scale,
  ]
}

export function toWorld(
  camera: Camera,
  viewport: Viewport,
  sx: number,
  sy: number,
): [number, number] {
  return [
    camera.x + (sx - viewport.width / 2) / camera.scale,
    camera.y + (sy - viewport.height / 2) / camera.scale,
  ]
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(Math.max(value, low), high)
}

/** Keep the zoom within limits and the centre on the map. */
export function limit(camera: Camera, viewport: Viewport): Camera {
  const fit = fitScale(viewport)
  return {
    x: clamp(camera.x, -WORLD_LIMIT, WORLD_LIMIT),
    y: clamp(camera.y, -WORLD_LIMIT, WORLD_LIMIT),
    scale: clamp(camera.scale, fit * MIN_ZOOM, fit * MAX_ZOOM),
  }
}

/** Move the view by a drag of `dx`, `dy` screen pixels: the map follows the hand. */
export function panBy(camera: Camera, viewport: Viewport, dx: number, dy: number): Camera {
  return limit(
    { ...camera, x: camera.x - dx / camera.scale, y: camera.y - dy / camera.scale },
    viewport,
  )
}

/** Zoom by `factor` and keep the world point under the screen point `(sx, sy)` where it is. */
export function zoomAt(
  camera: Camera,
  viewport: Viewport,
  sx: number,
  sy: number,
  factor: number,
): Camera {
  const [wx, wy] = toWorld(camera, viewport, sx, sy)
  const scale = limit({ ...camera, scale: camera.scale * factor }, viewport).scale
  return limit(
    {
      scale,
      x: wx - (sx - viewport.width / 2) / scale,
      y: wy - (sy - viewport.height / 2) / scale,
    },
    viewport,
  )
}

/** How much zoom there is compared with the whole map in view; 1 means the whole map. */
export function zoomLevel(camera: Camera, viewport: Viewport): number {
  return camera.scale / fitScale(viewport)
}

/** Move the view to a world point, zooming in to at least `zoom` times the fitting scale. */
export function centerOn(
  camera: Camera,
  viewport: Viewport,
  x: number,
  y: number,
  zoom: number,
): Camera {
  const scale = Math.max(camera.scale, fitScale(viewport) * zoom)
  return limit({ x, y, scale }, viewport)
}
