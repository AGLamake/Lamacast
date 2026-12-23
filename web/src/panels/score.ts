import { findLayer, findMap } from '../catalog'
import type { SessionRow } from '../recording'

export interface Score {
  allies: number
  axis: number
  alliedFaction: string | undefined
  axisFaction: string | undefined
  /** The numbers are morale, as Conquest counts it. */
  morale: boolean
}

/** The score of the match, or morale in Conquest, and who is playing. */
export function scoreOf(session: SessionRow): Score {
  const layer = findLayer(session.map)
  const map = findMap(layer?.map ?? '')
  const mode = layer?.mode ?? session.mode
  const morale = mode === 'conquest' ? session.morale : null
  const [allies, axis] = morale ? morale.slice(1) : [session.allied_score, session.axis_score]
  return {
    allies,
    axis,
    // Live servers do not name the factions, the map does.
    alliedFaction: session.allied_faction || map?.allies,
    axisFaction: session.axis_faction || map?.axis,
    morale: morale !== null,
  }
}
