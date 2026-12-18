import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { FailReason } from './source'

interface Props {
  busy: boolean
  error: FailReason | null
  onFile: (file: File) => void
}

/** The start page of file mode: choose a recording or drop it on the page. */
export function OpenRecording({ busy, error, onFile }: Props) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault()
        setOver(false)
        const [file] = event.dataTransfer.files
        if (file) onFile(file)
      }}
      className={`flex flex-col items-center gap-4 rounded border-2 border-dashed p-12 text-center ${
        over ? 'border-accent bg-panel' : 'border-line'
      }`}
    >
      <p className="text-lg">{t('file.drop')}</p>
      <button
        type="button"
        disabled={busy}
        onClick={() => input.current?.click()}
        className="rounded border border-line px-4 py-2 hover:border-accent disabled:opacity-50"
      >
        {busy ? t('file.loading') : t('file.choose')}
      </button>
      <input
        ref={input}
        type="file"
        accept=".lcast"
        hidden
        data-testid="recording-input"
        onChange={(event) => {
          const [file] = event.target.files ?? []
          if (file) onFile(file)
          event.target.value = ''
        }}
      />
      <p className="text-sm text-slate-400">{t('file.private')}</p>
      {error && (
        <p role="alert" className="text-sm text-red-400">
          {t(`file.error.${error}`)}
        </p>
      )}
    </div>
  )
}
