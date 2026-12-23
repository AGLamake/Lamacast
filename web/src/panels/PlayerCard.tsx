import { useTranslation } from 'react-i18next'
import { kd } from '../analysis/stats'
import { loadoutName, roleName } from '../catalog/names'
import type { PlayerRow } from '../recording'
import { sideColour } from './sideColour'

const SCORES = ['combat', 'offense', 'defense', 'support'] as const

function fullName({ clantag, name }: PlayerRow): string {
  return clantag ? `[${clantag}] ${name}` : name
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt className="text-xs text-slate-400">{label}</dt>
      <dd className="font-semibold tabular-nums">{value}</dd>
    </div>
  )
}

/** Who a player is and how they are doing. */
function PlayerFacts({ player }: { player: PlayerRow }) {
  const { t, i18n } = useTranslation()
  return (
    <>
      <h2 className={`break-words pr-5 font-semibold ${sideColour(player.side)}`}>
        {fullName(player)}
      </h2>
      <p>
        {roleName(player.role, i18n.language)} · {player.unit || t('board.noSquad')}
      </p>
      <p className="text-slate-400">
        {t('player.level', { level: player.level })}
        {player.loadout && ` · ${loadoutName(player.loadout, i18n.language)}`}
      </p>
      <dl className="mt-2 grid grid-cols-3 gap-x-3 gap-y-1 border-t border-line pt-2">
        <Stat label={t('player.kills')} value={player.kills} />
        <Stat label={t('player.deaths')} value={player.deaths} />
        <Stat label={t('board.kd')} value={kd(player).toFixed(2)} />
      </dl>
      <dl className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1">
        {SCORES.map((name) => (
          <Stat key={name} label={t(`board.${name}`)} value={player[`${name}_score`]} />
        ))}
      </dl>
    </>
  )
}

interface CardProps {
  player: PlayerRow
  onFollow: () => void
  onClose: () => void
}

/** The selected player, with a button to bring the camera back to them. */
export function PlayerCard({ player, onFollow, onClose }: CardProps) {
  const { t } = useTranslation()
  return (
    <section
      aria-label={t('player.card')}
      className="absolute bottom-3 right-3 w-60 rounded border border-line bg-ink/90 p-3 text-sm"
    >
      <button
        type="button"
        aria-label={t('player.close')}
        title={t('player.close')}
        onClick={onClose}
        className="absolute right-2 top-1 text-lg text-slate-400 hover:text-slate-100"
      >
        ×
      </button>
      <PlayerFacts player={player} />
      {player.pos ? (
        <button
          type="button"
          onClick={onFollow}
          className="mt-3 w-full rounded border border-line px-3 py-1 hover:border-accent"
        >
          {t('player.follow')}
        </button>
      ) : (
        <p className="mt-3 text-slate-400">{t('player.offMap')}</p>
      )}
    </section>
  )
}

/** What the pointer is over: one player in full, or the crew of a vehicle line by line. */
export function PlayerTooltip({ players }: { players: readonly PlayerRow[] }) {
  const { i18n } = useTranslation()
  if (players.length === 1) return <PlayerFacts player={players[0]} />
  return (
    <ul className="flex flex-col gap-1">
      {players.map((player) => (
        <li key={player.id} className="flex justify-between gap-4 whitespace-nowrap">
          <span className={sideColour(player.side)}>{fullName(player)}</span>
          <span className="text-slate-400">
            {roleName(player.role, i18n.language)} · {player.kills}/{player.deaths}
          </span>
        </li>
      ))}
    </ul>
  )
}
