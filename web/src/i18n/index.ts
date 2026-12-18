import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import en from './en.json'
import ru from './ru.json'

export const LANGUAGES = ['en', 'ru'] as const
export type Language = (typeof LANGUAGES)[number]

const STORAGE_KEY = 'lamacast.language'

function isLanguage(value: string | null): value is Language {
  return LANGUAGES.some((language) => language === value)
}

/** The saved choice wins; otherwise the browser language, English by default. */
export function detectLanguage(saved: string | null, browser: string): Language {
  if (isLanguage(saved)) return saved
  return browser.toLowerCase().startsWith('ru') ? 'ru' : 'en'
}

export function saveLanguage(language: Language): void {
  localStorage.setItem(STORAGE_KEY, language)
}

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, ru: { translation: ru } },
  lng: detectLanguage(localStorage.getItem(STORAGE_KEY), navigator.language),
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
})

export default i18n
