import raw from '../../../lamacast/catalog/catalog.json'

/** The part of the game catalog the map needs: maps and the capture points of each layer. */
export type Mode = 'warfare' | 'offensive' | 'skirmish' | 'conquest'
export const MODES: readonly Mode[] = ['warfare', 'offensive', 'skirmish', 'conquest']

export interface MapInfo {
  id: string
  name: string
  pretty_name: string
  short_name: string
  /** Short names of the factions, such as US and GER. */
  allies: string
  axis: string
  orientation: 'horizontal' | 'vertical'
  allies_direction: string
}

export interface Objective {
  id: string
  name: string
  /** World centimetres. */
  pos: [number, number, number]
  radius: number
}

export interface Layer {
  id: string
  map: string
  mode: Mode
  time: string
  weather: string
  attacker: 'allies' | 'axis' | null
  layout: { sectors: Objective[][] }
}

export interface Role {
  id: number
  name: string
  pretty_name: string
  kind: string
  aliases: string[]
}

export interface Loadout {
  name: string
}

export interface Weapon {
  id: string
  name: string
  kind: string
}

const data = raw as unknown as {
  maps: MapInfo[]
  layers: Layer[]
  roles: Role[]
  loadouts: Loadout[]
  weapons: Weapon[]
}

export const maps: readonly MapInfo[] = data.maps
export const layers: readonly Layer[] = data.layers
export const roles: readonly Role[] = data.roles
export const loadouts: readonly Loadout[] = data.loadouts

const mapsById = new Map(maps.map((map) => [map.id.toLowerCase(), map]))
const rolesByName = new Map(
  roles.flatMap((role) =>
    [role.name, ...role.aliases].map((name) => [squash(name), role] as const),
  ),
)
const loadoutsByName = new Map(loadouts.map((loadout) => [loadout.name.toLowerCase(), loadout]))
const weaponsById = new Map(data.weapons.map((weapon) => [weapon.id.toLowerCase(), weapon]))
const layersById = new Map(layers.map((layer) => [layer.id.toLowerCase(), layer]))

function squash(name: string): string {
  return name.toLowerCase().replace(/[^a-z]/g, '')
}

/** A role by the name a recording uses; spaces, case and old spellings do not matter. */
export function findRole(name: string): Role | undefined {
  return rolesByName.get(squash(name))
}

export function findLoadout(name: string): Loadout | undefined {
  return loadoutsByName.get(name.toLowerCase())
}

/** The weapon of a kill-feed line; one the catalog lacks comes back under the name it was logged with. */
export function findWeapon(id: string): Weapon & { known: boolean } {
  const found = weaponsById.get(id.toLowerCase())
  return found ? { ...found, known: true } : { id, name: id, kind: 'Unknown', known: false }
}

/** Every weapon the game knows, in catalog order. */
export function allWeapons(): Weapon[] {
  return data.weapons
}

export function findMap(id: string): MapInfo | undefined {
  return mapsById.get(id.toLowerCase())
}

/** Layers are looked up by the id the server reports, in any letter case. */
export function findLayer(id: string): Layer | undefined {
  return layersById.get(id.toLowerCase())
}

export function layersOf(mode: Mode): Layer[] {
  return layers.filter((layer) => layer.mode === mode)
}

export function objectivesOf(layer: Layer): Objective[] {
  return layer.layout.sectors.flat()
}
