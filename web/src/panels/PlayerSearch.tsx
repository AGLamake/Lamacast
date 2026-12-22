import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { PlayerRow } from '../recording'
import { sideColour } from './sideColour'

const MAX_FOUND = 8

interface Props {
  players: readonly PlayerRow[]
  onPick: (id: string) => void
}

/** Finds a player by a part of the name; Enter takes the first one. */
export function PlayerSearch({ players, onPick }: Props) {
  const { t } = useTranslation()
  const [query, setQuery] = useState('')
  const wanted = query.trim().toLowerCase()
  const found = wanted
    ? players.filter((player) => player.name.toLowerCase().includes(wanted)).slice(0, MAX_FOUND)
    : []

  function pick(id: string) {
    onPick(id)
    setQuery('')
  }

  return (
    <form
      role="search"
      onSubmit={(event) => {
        event.preventDefault()
        if (found.length > 0) pick(found[0].id)
      }}
      className="absolute bottom-3 left-3 w-56 rounded border border-line bg-ink/90 text-sm"
    >
      {wanted && found.length === 0 && (
        <p className="px-3 py-2 text-slate-400">{t('player.notFound')}</p>
      )}
      {found.length > 0 && (
        <ul className="py-1">
          {found.map((player) => (
            <li key={player.id}>
              <button
                type="button"
                onClick={() => pick(player.id)}
                className="flex w-full justify-between gap-2 px-3 py-1 text-left hover:bg-panel"
              >
                <span className={`truncate ${sideColour(player.side)}`}>{player.name}</span>
                <span className="text-slate-400">{player.unit}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <input
        type="search"
        aria-label={t('player.search')}
        placeholder={t('player.search')}
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        onKeyDown={(event) => event.key === 'Escape' && setQuery('')}
        className="w-full bg-transparent px-3 py-2 outline-none"
      />
    </form>
  )
}
