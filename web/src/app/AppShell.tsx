import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { OpenRecording } from '../file/OpenRecording'
import { Viewer } from '../file/Viewer'
import { useRecording } from '../file/useRecording'
import { LiveViewer } from '../live/LiveViewer'
import type { OpenSocket } from '../live/useStream'
import { Recordings } from './Recordings'
import { Servers } from './Servers'
import { recordingUrl, socketUrl, type AppLink, type Status } from './control'
import { useControl } from './useControl'

type Ask = ReturnType<typeof useControl>['ask']

function RecordButton({ status, ask }: { status: Status; ask: Ask }) {
  const { t } = useTranslation()
  if (status.live?.state !== 'live') return null
  if (status.recording)
    return (
      <span className="flex items-center gap-2">
        <span className="font-semibold text-red-500">● {t('record.on')}</span>
        <button
          type="button"
          onClick={() => void ask('stop_recording')}
          className="rounded border border-line px-3 py-1 hover:border-accent"
        >
          {t('record.stop')}
        </button>
      </span>
    )
  return (
    <button
      type="button"
      onClick={() => void ask('record')}
      className="rounded border border-red-600 px-3 py-1 text-red-400 hover:bg-red-600/10"
    >
      {t('record.start')}
    </button>
  )
}

/** The desktop app: saved servers and recordings, the live view, and opening a recording. */
export function AppShell({ link, open }: { link: AppLink; open?: OpenSocket }) {
  const { t } = useTranslation()
  const control = useMemo(() => socketUrl(link, 'control'), [link])
  const stream = useMemo(() => socketUrl(link, 'stream'), [link])
  const { link: state, status, ask } = useControl(control, open)
  const { loaded, openFile, openUrl, close } = useRecording()

  if (loaded.status === 'ready')
    return <Viewer reader={loaded.reader} name={loaded.name} onClose={close} />
  if (state === 'lost') return <p className="text-amber-400">{t('core.lost')}</p>
  if (!status) return <p className="text-slate-400">{t('live.connecting')}</p>
  if (status.live?.state === 'connecting')
    return <p className="text-slate-400">{t('servers.connecting', { name: status.live.name })}</p>
  if (status.live)
    return (
      <LiveViewer
        key={status.live.session}
        url={stream}
        open={open}
        onClose={() => void ask('disconnect')}
        actions={<RecordButton status={status} ask={ask} />}
      />
    )
  return (
    <div className="mx-auto grid h-full min-h-0 max-w-6xl grid-cols-2 gap-6 overflow-auto">
      <Servers ask={ask} />
      <div className="flex flex-col gap-6">
        <Recordings
          ask={ask}
          version={status.recording?.name ?? ''}
          onOpen={(name) => void openUrl(recordingUrl(link, name))}
        />
        <OpenRecording
          busy={loaded.status === 'loading'}
          error={loaded.status === 'error' ? loaded.reason : null}
          onFile={openFile}
        />
      </div>
    </div>
  )
}
