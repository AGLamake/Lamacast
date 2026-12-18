import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { LanguageSwitch } from './components/LanguageSwitch'

export function App() {
  const { t, i18n } = useTranslation()

  useEffect(() => {
    document.documentElement.lang = i18n.language
    document.title = t('app.title')
  }, [i18n.language, t])

  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col gap-6 p-8">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-accent">{t('app.title')}</h1>
        <LanguageSwitch />
      </header>
      <p className="text-lg">{t('app.tagline')}</p>
      <p className="rounded border border-line bg-panel p-4 text-sm text-slate-400">
        {t('app.status')}
      </p>
    </main>
  )
}
