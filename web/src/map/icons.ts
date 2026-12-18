import { findRole } from '../catalog'

const files = import.meta.glob('../../assets/icons/{roles,spawns}/*.svg', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

const spawnFiles = import.meta.glob('../../assets/icons/spawns/*.png', {
  query: '?url',
  import: 'default',
  eager: true,
}) as Record<string, string>

const svg = new Map(
  Object.entries(files).map(([path, text]) => [path.split('/').pop()!.replace('.svg', ''), text]),
)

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
  return RENAMED[name] ?? (svg.has(name) ? name : null)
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

/** Load every icon once, white so that it reads on top of a side-coloured disc. */
export function loadIcons(onLoad: () => void): Icons {
  const images = new Map<string, HTMLImageElement>()
  const painted = new Map<string, CanvasImageSource>()
  const load = (name: string, src: string) => {
    const image = new Image()
    image.onload = () => {
      images.set(name, image)
      onLoad()
    }
    image.src = src
  }
  for (const [name, text] of svg) {
    load(
      name,
      `data:image/svg+xml,${encodeURIComponent(text.replaceAll('currentColor', '#ffffff'))}`,
    )
  }
  for (const [path, url] of Object.entries(spawnFiles)) {
    load(path.split('/').pop()!.replace('.png', ''), url)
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
      painted.set(key, made)
      return made
    },
  }
}

export const iconNames = (): string[] => [
  ...svg.keys(),
  ...Object.keys(spawnFiles).map((p) => p.split('/').pop()!.replace('.png', '')),
]
