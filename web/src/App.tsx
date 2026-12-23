import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { AppShell } from './app/AppShell'
import { appLink } from './app/control'
import { LanguageSwitch } from './components/LanguageSwitch'
import { DemoMap } from './demo/DemoMap'
import { OpenRecording } from './file/OpenRecording'
import { Viewer } from './file/Viewer'
import { recordingUrl } from './file/source'
import { useRecording } from './file/useRecording'
import { LiveViewer } from './live/LiveViewer'
import { OverlaySetup } from './overlay/OverlaySetup'
import { streamUrl } from './live/stream'

/** The token is read once and then dropped from the address bar. */
function dropToken() {
  if (location.hash) history.replaceState(null, '', location.pathname + location.search)
}

/** The stream the page was opened for. */
function takeStreamUrl(): URL | null {
  const url = streamUrl(location)
  if (url) dropToken()
  return url
}

/** The desktop app, if the page was opened by it. */
function takeAppLink() {
  const link = appLink(location)
  if (link) dropToken()
  return link
}

export function App() {
  const { t, i18n } = useTranslation()
  const { loaded, openFile, openUrl, close, fail } = useRecording()
  const demo = new URLSearchParams(location.search).has('demo')
  const [stream, setStream] = useState(takeStreamUrl)
  const [app] = useState(takeAppLink)
  const [setup, setSetup] = useState(() => new URLSearchParams(location.search).has('setup'))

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
    <main className="flex h-screen flex-col gap-3 px-6 py-4">
      <header className="flex items-baseline gap-4">
        <h1 className="text-2xl font-semibold text-accent">{t('app.title')}</h1>
        <p className="mr-auto text-slate-400">{t('app.tagline')}</p>
        {(app || setup) && (
          <button
            type="button"
            aria-pressed={setup}
            onClick={() => setSetup(!setup)}
            className="rounded border border-line px-3 py-1 text-sm hover:border-accent aria-pressed:border-accent aria-pressed:text-accent"
          >
            {t('setup.title')}
          </button>
        )}
        <LanguageSwitch />
      </header>
      <div className="min-h-0 flex-1">
        {setup ? (
          <OverlaySetup app={app} />
        ) : demo ? (
          <DemoMap />
        ) : app ? (
          <AppShell link={app} />
        ) : stream ? (
          <LiveViewer url={stream} onClose={() => setStream(null)} />
        ) : loaded.status === 'ready' ? (
          <Viewer reader={loaded.reader} name={loaded.name} onClose={close} />
        ) : (
          <div className="mx-auto h-full max-w-6xl">
            <OpenRecording
              busy={loaded.status === 'loading'}
              error={loaded.status === 'error' ? loaded.reason : null}
              onFile={openFile}
            />
          </div>
        )}
      </div>
    </main>
  )
}
