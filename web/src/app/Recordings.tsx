import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { RecordingInfo } from './control'

type Ask = <T = unknown>(op: string, fields?: Record<string, unknown>) => Promise<T>

interface Props {
  ask: Ask
  /** Changes when a recording is started or finished, so the list is read again. */
  version: string
  onOpen: (name: string) => void
}

/** The matches recorded by this app, newest first. */
export function Recordings({ ask, version, onOpen }: Props) {
  const { t, i18n } = useTranslation()
  const [recordings, setRecordings] = useState<RecordingInfo[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    ask<RecordingInfo[]>('recordings').then(setRecordings, () => setRecordings([]))
  }, [ask, version])

  return (
    <section aria-label={t('recordings.title')} className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">{t('recordings.title')}</h2>
        <button
          type="button"
          onClick={() => {
            setError('')
            ask('open_recordings').catch((reason: Error) => setError(reason.message))
          }}
          className="rounded border border-line px-3 py-1 text-sm hover:border-accent"
        >
          {t('recordings.openFolder')}
        </button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-red-400">
          {error}
        </p>
      )}
      {recordings.length === 0 && <p className="text-slate-400">{t('recordings.none')}</p>}
      <ul className="flex flex-col gap-2">
        {recordings.map((recording) => (
          <li
            key={recording.name}
            className="flex items-center gap-2 rounded border border-line p-2 text-sm"
          >
            <span className="text-slate-100">
              {new Date(recording.modified).toLocaleString(i18n.language)}
            </span>
            <span className="text-slate-400">
              {(recording.size / 1_000_000).toFixed(1)} {t('recordings.mb')}
            </span>
            <button
              type="button"
              onClick={() => onOpen(recording.name)}
              className="ml-auto rounded border border-line px-3 py-1 hover:border-accent"
              aria-label={t('recordings.openNamed', { name: recording.name })}
            >
              {t('recordings.open')}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
