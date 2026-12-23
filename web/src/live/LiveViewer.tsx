import { useMemo, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { mapName } from '../catalog/names'
import { MatchMap } from '../file/MatchMap'
import { useDisplay } from '../map/display'
import { ChatPanel } from '../panels/ChatPanel'
import { KillFeed } from '../panels/KillFeed'
import { Scoreboard } from '../panels/Scoreboard'
import { chatOf, killsOf, lastBefore } from '../panels/feed'
import { usePanels } from '../panels/usePanels'
import type { StreamState } from './stream'
import { useLiveScene } from './useLiveScene'
import { useStream, type OpenSocket } from './useStream'

const FEED_LINES = 30

interface Props {
  url: URL
  onClose: () => void
  open?: OpenSocket
  /** More buttons for the toolbar, such as recording in the app. */
  actions?: ReactNode
}

function StatusLine({ state, onRetry }: { state: StreamState; onRetry: () => void }) {
  const { t } = useTranslation()
  if (state.status === 'streaming')
    return (
      <span className="rounded bg-red-600 px-2 py-0.5 text-xs font-semibold text-white">
        {t(state.source === 'replay' ? 'live.replay' : 'live.live')}
      </span>
    )
  if (state.status === 'ended') return <span className="text-slate-400">{t('live.ended')}</span>
  if (state.status === 'version') return <span className="text-amber-400">{t('live.version')}</span>
  if (state.status === 'lost')
    return (
      <span className="flex items-center gap-2 text-amber-400">
        {t('live.lost')}
        <button
          type="button"
          onClick={onRetry}
          className="rounded border border-line px-2 py-0.5 text-slate-100 hover:border-accent"
        >
          {t('live.retry')}
        </button>
      </span>
    )
  return <span className="text-slate-400">{t('live.connecting')}</span>
}

/** A match streamed by Lamacast, live or replayed, shown the way a recording is. */
export function LiveViewer({ url, onClose, open, actions }: Props) {
  const { t, i18n } = useTranslation()
  const { language } = i18n
  const { state, retry } = useStream(url, open)
  const [selected, setSelected] = useState<string | null>(null)
  const [display, setDisplay] = useDisplay()
  const { root, layout, board, bare, mapOnly, toggleBoard, toggleFull } = usePanels()
  const { scene, time } = useLiveScene(state, { selected, language, ...display })
  const { latest } = state
  const kills = useMemo(() => killsOf(state.events), [state.events])
  const chat = useMemo(() => chatOf(state.events), [state.events])

  return (
    <div ref={root} className={layout}>
      <div className={mapOnly ? 'hidden' : 'flex flex-wrap items-center gap-3 text-sm'}>
        <StatusLine state={state} onRetry={retry} />
        {latest && (
          <span className="text-slate-400">
            {latest.session.server} · {mapName(latest.session.map, language)}
          </span>
        )}
        <span className="ml-auto" />
        {actions}
        <button
          type="button"
          aria-pressed={board}
          title={t('board.keys')}
          onClick={toggleBoard}
          className="rounded border border-line px-3 py-1 hover:border-accent"
        >
          {board ? t('board.hide') : t('board.show')}
        </button>
        <button
          type="button"
          onClick={onClose}
          className="rounded border border-line px-3 py-1 hover:border-accent"
        >
          {t('live.close')}
        </button>
      </div>
      {board && <Scoreboard players={latest?.players ?? []} />}
      <div className={board ? 'hidden' : 'flex min-h-0 flex-1 gap-3'}>
        <MatchMap
          scene={scene}
          frame={latest}
          onSelect={setSelected}
          display={display}
          onDisplay={setDisplay}
          bare={bare}
          onFullscreen={toggleFull}
        />
        <aside
          className={mapOnly ? 'hidden' : 'grid w-80 shrink-0 grid-rows-2 gap-3 overflow-hidden'}
        >
          <KillFeed lines={lastBefore(kills, time, FEED_LINES)} />
          <ChatPanel lines={lastBefore(chat, time, FEED_LINES)} />
        </aside>
      </div>
    </div>
  )
}
