import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type StreamState, streamUrl } from '../live/stream'
import { type OpenSocket, useStream } from '../live/useStream'
import { givesAway } from './ghosting'
import type { OverlayKind } from './options'
import { useReconnect } from './useOverlayStream'

interface Props {
  link: string
  kind: OverlayKind
  /** The stream is the one of this app, which always sends everything. */
  own: boolean
  open?: OpenSocket
}

function answerOf(state: StreamState): string {
  if (state.status === 'version') return 'setup.version'
  if (state.status !== 'streaming') return 'setup.noAnswer'
  if (state.source === 'replay') return 'setup.replay'
  return `setup.view.${state.view}`
}

/** The link to copy, and what its stream answers right now. */
export function LinkBox({ link, kind, own, open }: Props) {
  const { t } = useTranslation()
  const url = useMemo(() => streamUrl(new URL(link))!, [link])
  const { state, retry } = useStream(url, open)
  useReconnect(state.status, retry)
  const [copied, setCopied] = useState<{ link: string; done: boolean } | null>(null)
  const result = copied?.link === link ? copied.done : null
  // A minimap on such a stream would only say that it does not draw it.
  const refused = kind === 'map' && (own || givesAway(state))

  function copy() {
    const write = navigator.clipboard?.writeText(link) ?? Promise.reject()
    write.then(
      () => setCopied({ link, done: true }),
      () => setCopied({ link, done: false }),
    )
  }

  if (refused)
    return (
      <p role="alert" className="rounded border border-amber-400 p-3 text-amber-400">
        {t(own ? 'setup.ownMap' : 'setup.fullMap')}
      </p>
    )
  return (
    <div className="flex flex-col gap-1">
      <p className="text-slate-400">{t(answerOf(state))}</p>
      <div className="flex gap-2">
        {/* The token stays off the screen, which may well be on the air. */}
        <input
          readOnly
          aria-label={t('setup.link')}
          value={result === false ? link : link.replace(/#token=.*/, '#token=…')}
          onFocus={(event) => event.target.select()}
          className="min-w-0 flex-1 rounded border border-line bg-ink px-2 py-1 font-mono"
        />
        <button type="button" onClick={copy} className="rounded border border-accent px-3 py-1">
          {t(result ? 'setup.copied' : 'setup.copy')}
        </button>
      </div>
      {result === false && <p className="text-amber-400">{t('setup.copyByHand')}</p>}
    </div>
  )
}
