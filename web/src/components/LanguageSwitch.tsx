import { useTranslation } from 'react-i18next'
import { LANGUAGES, saveLanguage, type Language } from '../i18n'

export function LanguageSwitch() {
  const { t, i18n } = useTranslation()

  function choose(language: Language) {
    saveLanguage(language)
    void i18n.changeLanguage(language)
  }

  return (
    <div role="group" aria-label={t('language.label')} className="flex gap-1">
      {LANGUAGES.map((language) => (
        <button
          key={language}
          type="button"
          aria-pressed={i18n.language === language}
          onClick={() => choose(language)}
          className="rounded border border-line px-3 py-1 text-sm uppercase hover:border-accent aria-pressed:border-accent aria-pressed:text-accent"
        >
          {language}
        </button>
      ))}
    </div>
  )
}
