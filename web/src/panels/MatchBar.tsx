import { useTranslation } from 'react-i18next'
import { findLayer, findMap } from '../catalog'
import { factionName } from '../catalog/names'
import type { SessionRow } from '../recording'
import { clock } from './clock'
import { factionIcon } from './factionIcons'

/** The emblem of a faction, as the game draws it. */
function Emblem({ faction }: { faction: string | undefined }) {
  const icon = factionIcon(faction ?? '')
  return icon && <img src={icon} alt="" className="size-5" />
}

/** The score of the match, or morale in Conquest, with the factions and the time left. */
export function MatchBar({ session }: { session: SessionRow }) {
  const { t, i18n } = useTranslation()
  const layer = findLayer(session.map)
  const map = findMap(layer?.map ?? '')
  const mode = layer?.mode ?? session.mode
  const morale = mode === 'conquest' ? session.morale : null
  const [allies, axis] = morale ? morale.slice(1) : [session.allied_score, session.axis_score]

  // Live servers do not name the factions, the map does.
  const alliedFaction = session.allied_faction || map?.allies
  const axisFaction = session.axis_faction || map?.axis

  return (
    <section
      aria-label={t('match.title')}
      className="pointer-events-none absolute left-1/2 top-3 flex -translate-x-1/2 flex-col items-center rounded border border-line bg-ink/80 px-4 py-1 tabular-nums"
    >
      <div className="flex items-center gap-3 whitespace-nowrap">
        <Emblem faction={alliedFaction} />
        <span className="text-sm text-allies">
          {alliedFaction ? factionName(alliedFaction, i18n.language) : t('board.allies')}
        </span>
        <strong className="text-lg">
          {allies} – {axis}
        </strong>
        <span className="text-sm text-axis">
          {axisFaction ? factionName(axisFaction, i18n.language) : t('board.axis')}
        </span>
        <Emblem faction={axisFaction} />
      </div>
      <div className="flex gap-2 text-xs text-slate-400">
        {morale && <span>{t('match.morale')}</span>}
        {/* Recordings converted from the old format do not know the time left. */}
        {session.remaining_time > 0 && (
          <span title={t('match.left')}>{clock(session.remaining_time * 1000)}</span>
        )}
      </div>
    </section>
  )
}
