import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PlayerName } from './KillFeed'
import { clock } from './clock'
import type { ChatLine, Channel } from './feed'

type Filter = 'all' | Channel
const FILTERS: Filter[] = ['all', 'team', 'unit']

/** The latest chat lines, with a switch for all messages, team chat or squad chat. */
export function ChatPanel({ lines }: { lines: readonly ChatLine[] }) {
  const { t } = useTranslation()
  const [filter, setFilter] = useState<Filter>('all')
  const shown = filter === 'all' ? lines : lines.filter((line) => line.channel === filter)

  return (
    <section aria-label={t('panels.chat')} className="flex min-h-0 flex-col gap-1">
      <div className="flex items-center gap-2">
        <h2 className="text-sm font-semibold text-slate-300">{t('panels.chat')}</h2>
        <div role="radiogroup" aria-label={t('panels.channel')} className="ml-auto flex gap-1">
          {FILTERS.map((name) => (
            <button
              key={name}
              type="button"
              role="radio"
              aria-checked={filter === name}
              onClick={() => setFilter(name)}
              className={`rounded border px-2 py-0.5 text-xs ${
                filter === name ? 'border-accent text-accent' : 'border-line text-slate-400'
              }`}
            >
              {t(`panels.channels.${name}`)}
            </button>
          ))}
        </div>
      </div>
      <ul className="flex min-h-0 flex-col gap-1 overflow-y-auto text-sm">
        {shown.length === 0 && <li className="text-slate-500">{t('panels.noChat')}</li>}
        {shown.map((line, index) => (
          <li key={`${line.t}-${index}`} className="break-words">
            <span className="tabular-nums text-slate-500">{clock(line.t)}</span>{' '}
            <span className="text-xs text-slate-500">[{t(`panels.channels.${line.channel}`)}]</span>{' '}
            <PlayerName who={line.player} />: {line.text}
          </li>
        ))}
      </ul>
    </section>
  )
}
