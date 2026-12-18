import { findRole } from '../catalog'

const files = import.meta.glob('../../assets/icons/{roles,spawns}/*.svg', {
  query: '?raw',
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
}

/** Load every icon once, white so that it reads on top of a side-coloured disc. */
export function loadIcons(onLoad: () => void): Icons {
  const images = new Map<string, HTMLImageElement>()
  for (const [name, text] of svg) {
    const image = new Image()
    image.onload = () => {
      images.set(name, image)
      onLoad()
    }
    image.src = `data:image/svg+xml,${encodeURIComponent(text.replaceAll('currentColor', '#ffffff'))}`
  }
  return { get: (icon) => images.get(icon) ?? null }
}

export const iconNames = (): string[] => [...svg.keys()]
