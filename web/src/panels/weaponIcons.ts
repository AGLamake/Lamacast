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

/** Guns that only exist on a vehicle are drawn as that vehicle: "75MM CANNON [Sd.Kfz.171 Panther]". */
const carried = new Set([
  'Mounted MG',
  'Tank Cannon',
  'Tank Coaxial MG',
  'Tank Hull MG',
  'Tank Recon',
  'Tank Smoke Screen',
])

/** The same vehicle as the kill feed and the catalog spell it differently. */
const vehicleAliases: Record<string, string> = {
  'Strumpanzer IV Brummbar': 'Sturmpanzer IV',
}

/** A machine gun on a tank without a named vehicle is drawn as the gun itself. */
const machineGuns: [RegExp, string][] = [
  [/\bDT\b/, 'DP-27'],
  [/M1919/, 'BROWNING M1919'],
  [/MG ?34/, 'MG34'],
]

function carrier(id: string, kind: string): string | undefined {
  const vehicle = carried.has(kind) ? /\[(.+)\]$/.exec(id)?.[1] : undefined
  return vehicle ? urls.get(squash(vehicleAliases[vehicle] ?? vehicle)) : undefined
}

function machineGun(id: string, kind: string): string | undefined {
  if (kind !== 'Tank Coaxial MG' && kind !== 'Tank Hull MG') return undefined
  const model = machineGuns.find(([pattern]) => pattern.test(id))
  return model ? urls.get(squash(model[1])) : undefined
}

/**
 * The picture of a weapon: its own from the game, the vehicle that carries it, the gun
 * itself for tank machine guns, or the icon of its kind.
 */
export function weaponIcon(id: string, name = '', kind = ''): string | null {
  const own = urls.get(squash(id)) ?? (name ? urls.get(squash(name)) : undefined)
  const byKind = kindIcons[kind] ? classUrls.get(squash(kindIcons[kind])) : undefined
  return own ?? carrier(id, kind) ?? machineGun(id, kind) ?? byKind ?? null
}
