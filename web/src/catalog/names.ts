import raw from '../../../lamacast/catalog/names.json'
import { findLoadout, findRole } from './index'

/** The game's own translations by language, kind and catalog key; English is the catalog itself. */
const translations: Record<string, { roles: Names; loadouts: Names } | undefined> = raw

type Names = Record<string, string | undefined>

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
