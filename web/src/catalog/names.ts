import raw from '../../../lamacast/catalog/names.json'
import {
  type Mode,
  findFaction,
  findLayer,
  findLoadout,
  findMap,
  findRole,
  findWeapon,
} from './index'

/** The game's own translations by language, kind and catalog key; English is the catalog itself. */
const translations: Record<string, Record<Kind, Names> | undefined> = raw

type Kind = 'maps' | 'modes' | 'points' | 'factions' | 'roles' | 'loadouts' | 'weapons'
type Names = Record<string, string | undefined>

const MODE_NAMES: Record<Mode, string> = {
  warfare: 'Warfare',
  offensive: 'Offensive',
  skirmish: 'Skirmish',
  conquest: 'Conquest',
}

/** The map of a layer id; a layer the catalog lacks stays as it was recorded. */
export function mapName(layerId: string, language: string): string {
  const map = findMap(findLayer(layerId)?.map ?? '')
  if (!map) return layerId
  return translations[language]?.maps[map.id] ?? map.pretty_name
}

export function modeName(mode: Mode, language: string): string {
  return translations[language]?.modes[mode] ?? MODE_NAMES[mode]
}

/** A capture point by its English name. */
export function pointName(name: string, language: string): string {
  return translations[language]?.points[name] ?? name
}

/** A faction as the game calls it in `language`; English keeps the recorded name, such as US. */
export function factionName(recorded: string, language: string): string {
  const faction = findFaction(recorded)
  return (faction && translations[language]?.factions[faction.short_name]) ?? recorded
}

/** The weapon, or the vehicle that ran someone over, of a kill-feed line. */
export function weaponName(recorded: string, language: string): string {
  const weapon = findWeapon(recorded)
  return translations[language]?.weapons[weapon.id] ?? weapon.name
}

/** A role as the game calls it in `language`; one the catalog lacks stays as it was recorded. */
export function roleName(recorded: string, language: string): string {
  const role = findRole(recorded)
  if (!role) return recorded
  return translations[language]?.roles[role.name] ?? role.pretty_name
}

/** A loadout as the game calls it in `language`; one the catalog lacks stays as it was recorded. */
export function loadoutName(recorded: string, language: string): string {
  const loadout = findLoadout(recorded)
  if (!loadout) return recorded
  return translations[language]?.loadouts[loadout.name] ?? loadout.name
}
