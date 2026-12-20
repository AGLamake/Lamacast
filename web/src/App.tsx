import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { LanguageSwitch } from './components/LanguageSwitch'
import { DemoMap } from './demo/DemoMap'
import { OpenRecording } from './file/OpenRecording'
import { Viewer } from './file/Viewer'
import { recordingUrl } from './file/source'
import { useRecording } from './file/useRecording'
import { LiveViewer } from './live/LiveViewer'
import { streamUrl } from './live/stream'

/** The stream the page was opened for; the token is then dropped from the address bar. */
function takeStreamUrl(): URL | null {
  const url = streamUrl(location)
  if (url && location.hash) history.replaceState(null, '', location.pathname + location.search)
  return url
}

export function App() {
  const { t, i18n } = useTranslation()
  const { loaded, openFile, openUrl, close, fail } = useRecording()
  const demo = new URLSearchParams(location.search).has('demo')
  const [stream, setStream] = useState(takeStreamUrl)

  useEffect(() => {
    document.documentElement.lang = i18n.language
    document.title = t('app.title')
  }, [i18n.language, t])

  useEffect(() => {
    if (!new URLSearchParams(location.search).has('url')) return
    const url = recordingUrl(location.search, location.href)
    if (url) void openUrl(url)
    else fail('url')
  }, [openUrl, fail])

  return (
    <main className="mx-auto flex h-screen max-w-6xl flex-col gap-4 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-accent">{t('app.title')}</h1>
        <LanguageSwitch />
      </header>
      <p className="text-slate-400">{t('app.tagline')}</p>
      <div className="min-h-0 flex-1">
        {demo ? (
          <DemoMap />
        ) : stream ? (
          <LiveViewer url={stream} onClose={() => setStream(null)} />
        ) : loaded.status === 'ready' ? (
          <Viewer reader={loaded.reader} name={loaded.name} onClose={close} />
        ) : (
          <OpenRecording
            busy={loaded.status === 'loading'}
            error={loaded.status === 'error' ? loaded.reason : null}
            onFile={openFile}
          />
        )}
      </div>
    </main>
  )
}
