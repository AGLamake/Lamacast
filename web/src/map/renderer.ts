import { pointName, roleName } from '../catalog/names'
import { type Camera, type Viewport, WORLD_LIMIT, playable, toScreen, zoomLevel } from './camera'
import { picksPoints } from '../analysis/active'
import type { VehicleKind } from '../analysis/vehicles'
import { type Icons, roleIcon } from './icons'
import { DEATH_MS, type Marker, type Scene, type Side } from './scene'

/** The part of CanvasRenderingContext2D the map uses; tests give a recording stand-in. */
export interface Ctx {
  fillStyle: string | CanvasGradient | CanvasPattern
  strokeStyle: string | CanvasGradient | CanvasPattern
  lineWidth: number
  font: string
  textAlign: CanvasTextAlign
  textBaseline: CanvasTextBaseline
  globalAlpha: number
  imageSmoothingQuality: ImageSmoothingQuality
  save(): void
  restore(): void
  clearRect(x: number, y: number, w: number, h: number): void
  fillRect(x: number, y: number, w: number, h: number): void
  beginPath(): void
  rect(x: number, y: number, w: number, h: number): void
  clip(): void
  moveTo(x: number, y: number): void
  lineTo(x: number, y: number): void
  arc(x: number, y: number, r: number, from: number, to: number): void
  stroke(): void
  fill(): void
  drawImage(image: CanvasImageSource, x: number, y: number, w: number, h: number): void
  fillText(text: string, x: number, y: number): void
  strokeText(text: string, x: number, y: number): void
}

const CELLS = 10
const SUB_CELLS = 3
const NO_SIDE_COLOR = '#aaaaaa'
const LABEL_ZOOM = 1.8
const MARKER_RADIUS = 5

function colorOf(scene: Scene, side: Side): string {
  return side === 'none' ? NO_SIDE_COLOR : scene.colors[side]
}

/** Draw one frame. Everything is computed from the camera, nothing is kept between frames. */
export function drawMap(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  ctx.clearRect(0, 0, viewport.width, viewport.height)
  drawImageLayer(ctx, viewport, camera, scene)
  if (scene.visible.territory) drawTerritory(ctx, viewport, camera, scene)
  drawGrid(ctx, viewport, camera, scene)
  if (scene.visible.points) drawPoints(ctx, viewport, camera, scene)
  drawSpawns(ctx, viewport, camera, scene)
  drawVehicles(ctx, viewport, camera, scene)
  if (scene.visible.players) {
    drawMarkers(ctx, viewport, camera, scene)
    drawDeaths(ctx, viewport, camera, scene)
  } else drawSelected(ctx, viewport, camera, scene)
}

/** The picture, cut to the playable band: nobody can go beyond it. */
function drawImageLayer(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  const half = playable(scene.orientation)
  const [x, y] = toScreen(camera, viewport, -half.x, -half.y)
  ctx.save()
  ctx.beginPath()
  ctx.rect(x, y, 2 * half.x * camera.scale, 2 * half.y * camera.scale)
  ctx.clip()
  const [left, top] = toScreen(camera, viewport, -WORLD_LIMIT, -WORLD_LIMIT)
  const size = 2 * WORLD_LIMIT * camera.scale
  if (scene.image) {
    ctx.drawImage(scene.image, left, top, size, size)
  } else {
    ctx.fillStyle = '#1b212a'
    ctx.fillRect(left, top, size, size)
  }
  ctx.restore()
}

/** Rows held by a side are tinted with its colour; rows in contest stay clear. */
function drawTerritory(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  const territory = scene.territory
  if (!territory) return
  const vertical = scene.orientation === 'vertical'
  const cell = (2 * WORLD_LIMIT) / CELLS
  // The band is ten cells along its long side, split into five rows of two cells each.
  const [columns, band] = vertical ? [2, 6] : [0, 10]
  const [fromRow, rowCount] = vertical ? [0, 10] : [2, 6]
  const along = vertical ? rowCount : band
  const across = vertical ? band : rowCount
  ctx.save()
  ctx.globalAlpha = 0.22
  territory.owners.forEach((owner, row) => {
    if (owner === 'none') return
    const start = (row * along) / territory.owners.length
    const length = along / territory.owners.length
    const [x, y] = vertical
      ? toScreen(
          camera,
          viewport,
          -WORLD_LIMIT + columns * cell,
          -WORLD_LIMIT + (fromRow + start) * cell,
        )
      : toScreen(
          camera,
          viewport,
          -WORLD_LIMIT + (columns + start) * cell,
          -WORLD_LIMIT + fromRow * cell,
        )
    const [w, h] = vertical ? [across * cell, length * cell] : [length * cell, across * cell]
    ctx.fillStyle = colorOf(scene, owner)
    ctx.fillRect(x, y, w * camera.scale, h * camera.scale)
  })
  ctx.restore()
}

/** The playable band: ten columns by six rows of cells, with a 3 by 3 grid inside each. */
function drawGrid(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  const vertical = scene.orientation === 'vertical'
  const [columns, rows] = vertical ? [2, 8] : [0, 10]
  const [fromRow, toRow] = vertical ? [0, 10] : [2, 8]
  const cell = (2 * WORLD_LIMIT) / CELLS
  const at = (column: number, row: number) =>
    toScreen(camera, viewport, -WORLD_LIMIT + column * cell, -WORLD_LIMIT + row * cell)

  ctx.save()
  ctx.beginPath()
  ctx.strokeStyle = 'rgba(255,255,255,0.7)'
  ctx.lineWidth = 2
  for (let column = columns; column <= rows; column++) {
    const [x, y1] = at(column, fromRow)
    const [, y2] = at(column, toRow)
    ctx.moveTo(x, y1)
    ctx.lineTo(x, y2)
  }
  for (let row = fromRow; row <= toRow; row++) {
    const [x1, y] = at(columns, row)
    const [x2] = at(rows, row)
    ctx.moveTo(x1, y)
    ctx.lineTo(x2, y)
  }
  ctx.stroke()

  ctx.beginPath()
  ctx.strokeStyle = 'rgba(255,255,255,0.3)'
  ctx.lineWidth = 1
  for (let column = columns; column < rows; column++) {
    for (let row = fromRow; row < toRow; row++) {
      for (let k = 1; k < SUB_CELLS; k++) {
        const [x, y] = at(column + k / SUB_CELLS, row)
        const [, yEnd] = at(column, row + 1)
        ctx.moveTo(x, y)
        ctx.lineTo(x, yEnd)
        const [xs, ys] = at(column, row + k / SUB_CELLS)
        const [xEnd] = at(column + 1, row)
        ctx.moveTo(xs, ys)
        ctx.lineTo(xEnd, ys)
      }
    }
  }
  ctx.stroke()

  if (zoomLevel(camera, viewport) >= LABEL_ZOOM)
    drawCellLabels(ctx, at, columns, rows, fromRow, toRow)
  ctx.restore()
}

function drawCellLabels(
  ctx: Ctx,
  at: (column: number, row: number) => [number, number],
  columns: number,
  lastColumn: number,
  fromRow: number,
  toRow: number,
): void {
  ctx.font = 'bold 14px sans-serif'
  ctx.textBaseline = 'top'
  ctx.fillStyle = '#ffffff'
  for (let column = columns; column < lastColumn; column++) {
    for (let row = fromRow; row < toRow; row++) {
      const [x, y] = at(column, row)
      label(ctx, `${String.fromCharCode(65 + column)}${row + 1}`, x + 5, y + 5)
    }
  }
}

const POINT_COLOR = '#000000'
const HATCH_GAP = 6
/** Points nobody can take right now step back behind the ones being fought for. */
const HELD_ALPHA = 0.55
/** One of the variants of a row whose active point is not known yet. */
const GUESS_ALPHA = 0.45

/** Capture points as on the map of the game: a black ring, hatched, with the name above. */
function drawPoints(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  const layer = scene.layer
  if (!layer) return
  const near = zoomLevel(camera, viewport) >= LABEL_ZOOM
  ctx.save()
  layer.layout.sectors.forEach((points, row) => {
    const owner = scene.territory?.owners[row] ?? 'none'
    const tint = owner === 'none' ? null : colorOf(scene, owner)
    const open = scene.territory?.contested.includes(row) ?? true
    const active = points.find((point) => point.id === scene.activePoints[row])
    const guess = !active && picksPoints(layer)
    const strength = guess ? GUESS_ALPHA : 1
    for (const point of active ? [active] : points) {
      const [x, y] = toScreen(camera, viewport, point.pos[0], point.pos[1])
      const r = point.radius * camera.scale
      drawPoint(ctx, x, y, r, tint, open, strength)
      if (near || !guess) drawPointName(ctx, x, y - r, point.name, scene.language)
    }
  })
  ctx.restore()
}

function drawPoint(
  ctx: Ctx,
  x: number,
  y: number,
  r: number,
  tint: string | null,
  open: boolean,
  strength: number,
): void {
  ctx.beginPath()
  ctx.arc(x, y, r, 0, Math.PI * 2)
  if (tint) {
    ctx.globalAlpha = 0.3 * strength
    ctx.fillStyle = tint
    ctx.fill()
  }
  ctx.globalAlpha = (open ? 1 : HELD_ALPHA) * strength
  ctx.strokeStyle = POINT_COLOR
  ctx.lineWidth = open ? 3 : 2
  ctx.stroke()
  hatch(ctx, x, y, r)
  ctx.globalAlpha = 1
}

/** Slanted lines across a circle, spaced the same at any zoom. */
function hatch(ctx: Ctx, x: number, y: number, r: number): void {
  ctx.beginPath()
  for (let d = HATCH_GAP / 2 - Math.ceil(r / HATCH_GAP) * HATCH_GAP; d < r; d += HATCH_GAP) {
    if (d <= -r) continue
    const half = Math.sqrt(r * r - d * d)
    // `d` runs down to the right, the line itself up to the right.
    ctx.moveTo(x + (d - half) * Math.SQRT1_2, y + (d + half) * Math.SQRT1_2)
    ctx.lineTo(x + (d + half) * Math.SQRT1_2, y + (d - half) * Math.SQRT1_2)
  }
  ctx.lineWidth = 1
  ctx.stroke()
}

function drawPointName(ctx: Ctx, x: number, top: number, name: string, language: string): void {
  ctx.font = 'bold 13px "Arial Narrow", "Roboto Condensed", sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'bottom'
  label(ctx, pointName(name, language).toLocaleUpperCase(language), x, top - 6)
}

/** Past this zoom the discs grow a role icon; before it a plain dot is easier to read. */
const ICON_ZOOM = 2.5
const ICON_RADIUS = 10.5
const ICON_RING = 1.5
const ICON_SIZE = 13
/** Closer still there is room for the names. */
const NAME_ZOOM = 4

function drawMarkers(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  const icons = zoomLevel(camera, viewport) >= ICON_ZOOM ? scene.icons : null
  const radius = icons ? ICON_RADIUS : MARKER_RADIUS
  const visible = (marker: Marker) => {
    const [x, y] = toScreen(camera, viewport, marker.x, marker.y)
    return (
      x >= -radius && y >= -radius && x <= viewport.width + radius && y <= viewport.height + radius
    )
  }

  for (const side of ['allies', 'axis', 'none'] as const) {
    ctx.fillStyle = colorOf(scene, side)
    ctx.beginPath()
    for (const marker of scene.markers) {
      if (marker.side !== side || !visible(marker)) continue
      const [x, y] = toScreen(camera, viewport, marker.x, marker.y)
      ctx.moveTo(x + radius, y)
      ctx.arc(x, y, radius, 0, Math.PI * 2)
    }
    ctx.fill()
  }
  if (icons) drawRoleIcons(ctx, viewport, camera, scene, icons, visible)
  if (zoomLevel(camera, viewport) >= NAME_ZOOM) drawNames(ctx, viewport, camera, scene, visible)
  drawSelected(ctx, viewport, camera, scene)
}

/** The icon in the colour of the side on a dark ground; the disc below it is left as a ring. */
function drawRoleIcons(
  ctx: Ctx,
  viewport: Viewport,
  camera: Camera,
  scene: Scene,
  icons: Icons,
  visible: (marker: Marker) => boolean,
): void {
  ctx.save()
  ctx.fillStyle = OUTLINE
  // The icons are shrunk several times over; without this their thin lines break up.
  ctx.imageSmoothingQuality = 'high'
  for (const marker of scene.markers) {
    const name = roleIcon(marker.role)
    const image = name && visible(marker) ? icons.tinted(name, colorOf(scene, marker.side)) : null
    if (!image) continue
    const [x, y] = toScreen(camera, viewport, marker.x, marker.y)
    ctx.beginPath()
    ctx.arc(x, y, ICON_RADIUS - ICON_RING, 0, Math.PI * 2)
    ctx.fill()
    ctx.drawImage(image, x - ICON_SIZE / 2, y - ICON_SIZE / 2, ICON_SIZE, ICON_SIZE)
  }
  ctx.restore()
}

function drawNames(
  ctx: Ctx,
  viewport: Viewport,
  camera: Camera,
  scene: Scene,
  visible: (marker: Marker) => boolean,
): void {
  ctx.save()
  ctx.font = '11px sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'bottom'
  for (const marker of scene.markers) {
    if (marker.id === scene.selected || !visible(marker)) continue
    const [x, y] = toScreen(camera, viewport, marker.x, marker.y)
    label(ctx, marker.name, x, y - ICON_RADIUS - 2)
  }
  ctx.restore()
}

const SPAWN_HALF = 9
const VEHICLE_ICON: Record<VehicleKind, string> = {
  armor: 'armor',
  artillery: 'artilleryengineer',
  transport: 'infantry',
}

const SPAWN_SIZE = 22
const OUTLINE = '#0b1220'

/** Garrisons (a ring with a dot) and outposts (a triangle in a triangle), as the game draws them. */
function drawSpawns(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  for (const spawn of scene.spawns) {
    if (spawn.kind === 'garrison' ? !scene.visible.garrisons : !scene.visible.outposts) continue
    const [x, y] = toScreen(camera, viewport, spawn.x, spawn.y)
    if (x < -SPAWN_SIZE || y < -SPAWN_SIZE) continue
    if (x > viewport.width + SPAWN_SIZE || y > viewport.height + SPAWN_SIZE) continue
    const outline = scene.icons?.tinted(spawn.kind, OUTLINE)
    const icon = scene.icons?.tinted(spawn.kind, colorOf(scene, spawn.side))
    if (outline) {
      const size = SPAWN_SIZE + 6
      ctx.drawImage(outline, x - size / 2, y - size / 2, size, size)
    }
    if (icon) ctx.drawImage(icon, x - SPAWN_SIZE / 2, y - SPAWN_SIZE / 2, SPAWN_SIZE, SPAWN_SIZE)
  }
}

/** Vehicles guessed from crews, drawn in place of the players inside. */
function drawVehicles(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  if (!scene.visible.vehicles) return
  for (const vehicle of scene.vehicles) {
    badge(ctx, viewport, camera, scene, vehicle, VEHICLE_ICON[vehicle.kind])
  }
}

function badge(
  ctx: Ctx,
  viewport: Viewport,
  camera: Camera,
  scene: Scene,
  at: { x: number; y: number; side: 'allies' | 'axis' },
  icon: string,
): void {
  const [x, y] = toScreen(camera, viewport, at.x, at.y)
  if (x < -SPAWN_HALF || y < -SPAWN_HALF) return
  if (x > viewport.width + SPAWN_HALF || y > viewport.height + SPAWN_HALF) return
  ctx.fillStyle = colorOf(scene, at.side)
  ctx.fillRect(x - SPAWN_HALF, y - SPAWN_HALF, SPAWN_HALF * 2, SPAWN_HALF * 2)
  const image = scene.icons?.get(icon)
  if (image) {
    const size = SPAWN_HALF * 1.5
    ctx.drawImage(image, x - size / 2, y - size / 2, size, size)
  }
}

const TRACE_COLOR = '#ffc832'
const TRACE_FADE = 600
const CROSS_HALF = 6

/** A line from the killer that fades quickly and a cross where the victim fell that fades slower. */
function drawDeaths(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  ctx.save()
  for (const death of scene.deaths) {
    const [x, y] = toScreen(camera, viewport, death.x, death.y)
    if (death.from && death.age < TRACE_FADE) {
      const [fromX, fromY] = toScreen(camera, viewport, death.from.x, death.from.y)
      ctx.globalAlpha = 1 - death.age / TRACE_FADE
      ctx.strokeStyle = TRACE_COLOR
      ctx.lineWidth = 2
      ctx.beginPath()
      ctx.moveTo(fromX, fromY)
      ctx.lineTo(x, y)
      ctx.stroke()
    }
    drawCross(ctx, x, y, death.age, colorOf(scene, death.side))
  }
  ctx.restore()
}

function drawCross(ctx: Ctx, x: number, y: number, age: number, color: string): void {
  ctx.globalAlpha = Math.max(1 - age / DEATH_MS, 0)
  ctx.beginPath()
  ctx.moveTo(x - CROSS_HALF, y - CROSS_HALF)
  ctx.lineTo(x + CROSS_HALF, y + CROSS_HALF)
  ctx.moveTo(x + CROSS_HALF, y - CROSS_HALF)
  ctx.lineTo(x - CROSS_HALF, y + CROSS_HALF)
  ctx.lineWidth = 6
  ctx.strokeStyle = OUTLINE
  ctx.stroke()
  ctx.lineWidth = 3
  ctx.strokeStyle = color
  ctx.stroke()
}

/** A ring around the clicked player and a label with who they are. */
function drawSelected(ctx: Ctx, viewport: Viewport, camera: Camera, scene: Scene): void {
  const marker = scene.markers.find((candidate) => candidate.id === scene.selected)
  if (!marker) return
  const [x, y] = toScreen(camera, viewport, marker.x, marker.y)
  ctx.save()
  ctx.beginPath()
  ctx.arc(x, y, ICON_RADIUS + 5, 0, Math.PI * 2)
  ctx.lineWidth = 2
  ctx.strokeStyle = '#ffffff'
  ctx.stroke()
  ctx.font = 'bold 13px sans-serif'
  ctx.textBaseline = 'middle'
  label(ctx, marker.name, x + ICON_RADIUS + 10, y - 8)
  ctx.font = '12px sans-serif'
  const role = roleName(marker.role, scene.language)
  label(ctx, [role, marker.unit].filter(Boolean).join(' · '), x + ICON_RADIUS + 10, y + 8)
  ctx.restore()
}

/** White text with a dark edge, readable on both the light and the dark parts of the map. */
function label(ctx: Ctx, text: string, x: number, y: number): void {
  ctx.lineWidth = 3
  ctx.strokeStyle = 'rgba(0,0,0,0.85)'
  ctx.strokeText(text, x, y)
  ctx.fillStyle = '#ffffff'
  ctx.fillText(text, x, y)
}
