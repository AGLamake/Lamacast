const files = import.meta.glob('../../assets/icons/weapons/*.png', {
  query: '?url',
  import: 'default',
  eager: true,
}) as Record<string, string>

const classFiles = import.meta.glob('../../assets/icons/weapon-classes/*.png', {
  query: '?url',
  import: 'default',
  eager: true,
}) as Record<string, string>

/** Letters and digits only, so "PPSH 41 W DRUM", "PPSH 41 WDRUM" and "ppsh41wdrum" are one name. */
function squash(name: string): string {
  return name.toLowerCase().replace(/[^a-z0-9]/g, '')
}

function byFileName(found: Record<string, string>): Map<string, string> {
  return new Map(
    Object.entries(found).map(([path, url]) => [
      squash(path.split('/').pop()!.replace('.png', '')),
      url,
    ]),
  )
}

const urls = byFileName(files)
const classUrls = byFileName(classFiles)

/** Weapons the game has no picture of in its kill feed share the icon of their kind. */
const kindIcons: Record<string, string> = {
  'Anti-Personnel Mine': 'mine',
  'Anti-Tank Gun': 'at-gun',
  Artillery: 'artillery',
  'Commander Ability': 'explosion',
  Healing: 'healing',
  'Mounted MG': 'mounted',
  Roadkill: 'roadkill',
  Smoke: 'smoke',
  Supplies: 'supplies',
  'Tank Cannon': 'tank-cannon',
  'Tank Coaxial MG': 'tank-coax',
  'Tank Hull MG': 'tank-hull',
  'Tank Recon': 'tank-recon',
  'Tank Smoke Screen': 'smoke',
  Unknown: 'explosion',
  Wrench: 'repair',
}

/** The weapon's own picture from the game, or the icon of its kind, or null. */
export function weaponIcon(id: string, name = '', kind = ''): string | null {
  const own = urls.get(squash(id)) ?? (name ? urls.get(squash(name)) : undefined)
  const byKind = kindIcons[kind] ? classUrls.get(squash(kindIcons[kind])) : undefined
  return own ?? byKind ?? null
}
