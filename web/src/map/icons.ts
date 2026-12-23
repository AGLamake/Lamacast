import { findRole } from '../catalog'

const drawings = import.meta.glob('../../assets/icons/roles/*.svg', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

const pictures = import.meta.glob('../../assets/icons/{roles,spawns}/*.png', {
  query: '?url',
  import: 'default',
  eager: true,
}) as Record<string, string>

const nameOf = (path: string) =>
  path
    .split('/')
    .pop()!
    .replace(/\.\w+$/, '')
const whiteSvg = (text: string) =>
  `data:image/svg+xml,${encodeURIComponent(text.replaceAll('currentColor', '#ffffff'))}`

/** Where each icon is loaded from: the game's own pictures, and drawings for what it has none of. */
const sources = new Map([
  ...Object.entries(drawings).map(([path, text]) => [nameOf(path), whiteSvg(text)] as const),
  ...Object.entries(pictures).map(([path, url]) => [nameOf(path), url] as const),
])

/** Roles whose icon is not named after them: the older names of the same two roles. */
const RENAMED: Record<string, string> = {
  operator: 'artilleryengineer',
  gunner: 'artillerysupport',
}

/** The icon for a role as a recording names it, or null for a role we do not know. */
export function roleIcon(role: string): string | null {
  const found = findRole(role)
  if (!found) return null
  const name = found.name.toLowerCase()
  return RENAMED[name] ?? (sources.has(name) ? name : null)
}

export interface Icons {
  /** The white icon of a role or of a spawn point, or null while it is still loading. */
  get(icon: string): CanvasImageSource | null
  /** The same icon painted in one colour, or null while it is still loading. */
  tinted(icon: string, color: string): CanvasImageSource | null
}

/** A copy of a white icon in `color`; the colour replaces the white and keeps the shape. */
function tint(image: HTMLImageElement, color: string): CanvasImageSource {
  const canvas = document.createElement('canvas')
  canvas.width = image.naturalWidth || image.width
  canvas.height = image.naturalHeight || image.height
  const ctx = canvas.getContext('2d')
  if (!ctx) return image
  ctx.drawImage(image, 0, 0)
  ctx.globalCompositeOperation = 'source-in'
  ctx.fillStyle = color
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  return canvas
}

/** Colours tried in the settings pile up; past this many painted icons start over. */
const PAINTED_KEPT = 500

/** Load every icon once, white; `tinted` paints it. */
export function loadIcons(onLoad: () => void): Icons {
  const images = new Map<string, HTMLImageElement>()
  const painted = new Map<string, CanvasImageSource>()
  for (const [name, src] of sources) {
    const image = new Image()
    image.onload = () => {
      images.set(name, image)
      onLoad()
    }
    image.src = src
  }
  return {
    get: (icon) => images.get(icon) ?? null,
    tinted(icon, color) {
      const key = `${icon} ${color}`
      const kept = painted.get(key)
      if (kept) return kept
      const image = images.get(icon)
      if (!image) return null
      const made = tint(image, color)
      if (painted.size >= PAINTED_KEPT) painted.clear()
      painted.set(key, made)
      return made
    },
  }
}

export const iconNames = (): string[] => [...sources.keys()]
