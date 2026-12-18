import type { Layer, MapInfo } from '../catalog'
import type { SessionRow } from '../recording'

export type Owner = 'allies' | 'axis' | 'none'

const ROWS = 5
const LOW_END_DIRECTIONS = ['left to right', 'top to bottom']

/** The five rows of the map in coordinate order, row 0 at the low end, and the ones in contest. */
export interface Territory {
  owners: readonly Owner[]
  contested: readonly number[]
}

const NONE: Territory = { owners: Array<Owner>(ROWS).fill('none'), contested: [] }

function inCoordinates(rowFromEdge: number, edgeIsLow: boolean): number {
  return edgeIsLow ? rowFromEdge : ROWS - 1 - rowFromEdge
}

/** Scores are rows held: 2:2 leaves the middle row open, 2:3 or 1:4 leave two. */
function warfare(allied: number, axis: number, alliesLow: boolean): Territory {
  const total = allied + axis
  const valid = allied >= 0 && allied <= ROWS && axis >= 0 && axis <= ROWS
  if (!valid || (total !== 4 && total !== 5)) return NONE
  const fromAllies = Array.from({ length: ROWS }, (_, i): Owner =>
    i < allied ? 'allies' : i >= ROWS - axis ? 'axis' : 'none',
  )
  let rows = total === 4 ? [allied] : [allied - 1, allied]
  if (total === ROWS && (allied === ROWS || axis === ROWS)) rows = []
  return {
    owners: alliesLow ? fromAllies : fromAllies.reverse(),
    contested: rows.map((row) => inCoordinates(row, alliesLow)),
  }
}

/** The attacker owns the rows it has taken, the defender the rest, and the next one is open. */
function offensive(
  attacker: Layer['attacker'],
  session: SessionRow,
  alliesLow: boolean,
): Territory {
  if (!attacker) return NONE
  const score = attacker === 'allies' ? session.allied_score : session.axis_score
  const taken = Math.max(0, Math.min(score, ROWS))
  const defender: Owner = attacker === 'allies' ? 'axis' : 'allies'
  const fromAttacker = Array.from({ length: ROWS }, (_, i): Owner =>
    i < taken ? attacker : defender,
  )
  const attackerLow = alliesLow === (attacker === 'allies')
  return {
    owners: attackerLow ? fromAttacker : fromAttacker.reverse(),
    contested: taken < ROWS ? [inCoordinates(taken, attackerLow)] : [],
  }
}

/** Skirmish and Conquest: every row with a point is in play, the owners are not known. */
function fixed(layer: Layer): Territory {
  const contested = layer.layout.sectors.flatMap((points, row) => (points.length ? [row] : []))
  return { owners: NONE.owners, contested }
}

/** Who holds which row of the map in a frame, from the layer and the score the server reports. */
export function territoryOf(
  layer: Layer,
  map: MapInfo | undefined,
  session: SessionRow,
): Territory {
  const alliesLow = map ? LOW_END_DIRECTIONS.includes(map.allies_direction) : true
  switch (layer.mode) {
    case 'warfare':
      return warfare(session.allied_score, session.axis_score, alliesLow)
    case 'offensive':
      return offensive(layer.attacker, session, alliesLow)
    case 'skirmish':
    case 'conquest':
      return fixed(layer)
    default:
      return NONE
  }
}
