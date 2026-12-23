import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { kd, sidePlayers, statsOf, type Side, type Stats } from '../analysis/stats'
import { roleName } from '../catalog/names'
import type { PlayerRow } from '../recording'

type Key =
  'name' | 'kills' | 'deaths' | 'kd' | 'teamKills' | 'combat' | 'offense' | 'defense' | 'support'

const COLUMNS: Key[] = [
  'kills',
  'deaths',
  'kd',
  'teamKills',
  'combat',
  'offense',
  'defense',
  'support',
]

interface Sort {
  key: Key
  down: boolean
}

function numbers(stats: Stats): Record<Exclude<Key, 'name'>, number> {
  return { ...stats, kd: kd(stats) }
}

function ofPlayer(p: PlayerRow): Record<Exclude<Key, 'name'>, number> {
  return numbers(statsOf([p]))
}

function compare(a: { name: string; n: Record<string, number> }, b: typeof a, sort: Sort): number {
  const diff = sort.key === 'name' ? a.name.localeCompare(b.name) : a.n[sort.key]! - b.n[sort.key]!
  return sort.down ? -diff : diff
}

/** Players of both sides by squad with their stats; a click on a column sorts squads and players. */
export function Scoreboard({ players }: { players: readonly PlayerRow[] }) {
  const [sort, setSort] = useState<Sort>({ key: 'combat', down: true })
  const pick = (key: Key) =>
    setSort((s) => ({ key, down: s.key === key ? !s.down : key !== 'name' }))
  return (
    <div className="grid min-h-0 flex-1 gap-3 overflow-auto lg:grid-cols-2">
      {(['allies', 'axis'] as const).map((side) => (
        <SideTable key={side} side={side} players={players} sort={sort} onSort={pick} />
      ))}
    </div>
  )
}

function SideTable(props: {
  side: Side
  players: readonly PlayerRow[]
  sort: Sort
  onSort: (key: Key) => void
}) {
  const { t, i18n } = useTranslation()
  const { side, sort, onSort } = props
  const members = useMemo(() => sidePlayers(props.players, side), [props.players, side])
  const squads = useMemo(() => {
    const groups = new Map<string, PlayerRow[]>()
    for (const p of members) groups.set(p.unit, [...(groups.get(p.unit) ?? []), p])
    return [...groups]
      .map(([unit, list]) => ({
        unit,
        name: unit,
        n: numbers(statsOf(list)),
        rows: list
          .map((p) => ({ p, name: p.name, n: ofPlayer(p) }))
          .sort((a, b) => compare(a, b, sort)),
      }))
      .sort((a, b) => (a.unit === '' ? 1 : b.unit === '' ? -1 : compare(a, b, sort)))
  }, [members, sort])
  const total = numbers(statsOf(members))
  const arrow = (key: Key) => (sort.key === key ? (sort.down ? ' ▼' : ' ▲') : '')
  const colour = side === 'allies' ? 'text-allies' : 'text-axis'
  const cell = (n: Record<string, number>, key: Key) =>
    key === 'kd' ? n[key]!.toFixed(2) : String(n[key])
  return (
    <section aria-label={t(`board.${side}`)} className="min-w-0">
      <h2 className={`mb-1 text-sm font-semibold ${colour}`}>
        {t(`board.${side}`)} · {members.length} {t('board.players')}
      </h2>
      <table className="w-full text-xs tabular-nums">
        <thead>
          <tr className="text-left text-slate-400">
            <th scope="col" className="py-1 pr-2">
              <button type="button" onClick={() => onSort('name')}>
                {t('board.name')}
                {arrow('name')}
              </button>
            </th>
            {COLUMNS.map((key) => (
              <th key={key} scope="col" className="px-1 text-right">
                <button type="button" onClick={() => onSort(key)}>
                  {t(`board.${key}`)}
                  {arrow(key)}
                </button>
              </th>
            ))}
          </tr>
          <tr className={`border-y border-line font-semibold ${colour}`}>
            <td className="py-1 pr-2">Σ</td>
            {COLUMNS.map((key) => (
              <td key={key} className="px-1 text-right">
                {cell(total, key)}
              </td>
            ))}
          </tr>
        </thead>
        {squads.map((squad) => (
          <tbody key={squad.unit} data-squad={squad.unit}>
            <tr className="bg-panel font-medium text-slate-200">
              <th scope="rowgroup" className="py-0.5 pr-2 text-left">
                {squad.unit || t('board.noSquad')}
              </th>
              {COLUMNS.map((key) => (
                <td key={key} className="px-1 text-right">
                  {cell(squad.n, key)}
                </td>
              ))}
            </tr>
            {squad.rows.map(({ p, n }) => (
              <tr key={p.id} className="text-slate-300">
                <td
                  className="max-w-40 truncate py-0.5 pl-3 pr-2"
                  title={`${p.name} · ${roleName(p.role, i18n.language)}`}
                >
                  {p.name}
                </td>
                {COLUMNS.map((key) => (
                  <td key={key} className="px-1 text-right">
                    {cell(n, key)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </section>
  )
}
