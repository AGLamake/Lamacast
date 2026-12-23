import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import type { Language } from '../i18n'
import type { Status } from '../live/stream'
import { type OpenSocket, useStream } from '../live/useStream'

const RETRY_MS = 3000

/** Connect again a while after the stream was lost or has ended. */
export function useReconnect(status: Status, retry: () => void) {
  useEffect(() => {
    if (status !== 'lost' && status !== 'ended') return
    const timer = setTimeout(retry, RETRY_MS)
    return () => clearTimeout(timer)
  }, [status, retry])
}

/**
 * The stream of an overlay on a transparent page. Nobody is there to press a button, so it
 * connects again by itself.
 */
export function useOverlayStream(url: URL, lang: Language | null, open?: OpenSocket) {
  const { i18n } = useTranslation()
  const { state, retry } = useStream(url, open)
  useReconnect(state.status, retry)

  useEffect(() => {
    if (lang) void i18n.changeLanguage(lang)
  }, [i18n, lang])

  useEffect(() => {
    document.body.style.backgroundColor = 'transparent'
  }, [])

  return state
}
