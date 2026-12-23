import { findFaction } from '../catalog'

const files = import.meta.glob('../../assets/icons/factions/*.png', {
  query: '?url',
  import: 'default',
  eager: true,
}) as Record<string, string>

/** Emblems by the short name; armies of one country share theirs. */
const emblems: Record<string, string> = {
  US: 'us',
  CW: 'british',
  B8A: 'british',
  CAN: 'canadian',
  SOV: 'soviet',
  GER: 'german',
  DAK: 'german',
}

/** The emblem of a faction by the name a recording or the catalog uses. */
export function factionIcon(name: string): string | null {
  const emblem = emblems[findFaction(name)?.short_name ?? '']
  return files[`../../assets/icons/factions/${emblem}.png`] ?? null
}
