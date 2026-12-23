import { useTranslation } from 'react-i18next'
import { findWeapon } from '../catalog'
import { weaponName } from '../catalog/names'
import { Newest } from './Newest'
import { clock } from './clock'
import { type KillLine, type Who, lineKeys } from './feed'
import { weaponIcon } from './weaponIcons'

const SIDE_TEXT: Record<Who['side'], string> = {
  allies: 'text-allies',
  axis: 'text-axis',
  none: 'text-slate-300',
}

export function PlayerName({ who }: { who: Who }) {
  return <span className={SIDE_TEXT[who.side]}>{who.name}</span>
}

/** The latest kills up to the shown moment, newest at the bottom, with the weapon of each. */
export function KillFeed({ lines }: { lines: readonly KillLine[] }) {
  const { t } = useTranslation()
  const keys = lineKeys(lines)
  return (
    <section aria-label={t('panels.kills')} className="flex min-h-0 flex-col gap-1">
      <h2 className="text-sm font-semibold text-slate-300">{t('panels.kills')}</h2>
      <Newest>
        {lines.length === 0 && <li className="text-slate-500">{t('panels.noKills')}</li>}
        {lines.map((line, index) => (
          <li key={keys[index]} className="flex flex-wrap items-baseline gap-x-1.5">
            <span className="tabular-nums text-slate-500">{clock(line.t)}</span>
            <PlayerName who={line.killer} />
            <Weapon id={line.weapon} />
            <PlayerName who={line.victim} />
            {line.teamKill && (
              <span className="rounded bg-red-500/20 px-1 text-xs text-red-300">
                {t('panels.teamKill')}
              </span>
            )}
          </li>
        ))}
      </Newest>
    </section>
  )
}

function Weapon({ id }: { id: string }) {
  const { i18n } = useTranslation()
  const weapon = findWeapon(id)
  const icon = weaponIcon(id, weapon.name, weapon.known ? weapon.kind : '')
  return (
    <span
      className="flex items-center gap-1 rounded bg-panel px-1.5 text-xs text-slate-200"
      title={weapon.kind}
    >
      {icon && <img src={icon} alt="" className="h-4 w-auto" />}
      {weaponName(id, i18n.language)}
    </span>
  )
}
