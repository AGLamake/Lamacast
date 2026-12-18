import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { LanguageSwitch } from './components/LanguageSwitch'
import { DemoMap } from './demo/DemoMap'

export function App() {
  const { t, i18n } = useTranslation()

  useEffect(() => {
    document.documentElement.lang = i18n.language
    document.title = t('app.title')
  }, [i18n.language, t])

  return (
    <main className="mx-auto flex h-screen max-w-6xl flex-col gap-4 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-accent">{t('app.title')}</h1>
        <LanguageSwitch />
      </header>
      <p className="text-slate-400">{t('app.tagline')}</p>
      <div className="min-h-0 flex-1">
        <DemoMap />
      </div>
    </main>
  )
}
