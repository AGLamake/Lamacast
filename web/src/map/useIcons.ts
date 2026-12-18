import { useEffect, useState } from 'react'
import { type Icons, loadIcons } from './icons'

let shared: Icons | null = null
const waiting = new Set<() => void>()

/** The role icons, loaded once for the whole page; the component redraws as they arrive. */
export function useIcons(): Icons {
  const [, setLoaded] = useState(0)
  useEffect(() => {
    const redraw = () => setLoaded((count) => count + 1)
    waiting.add(redraw)
    return () => {
      waiting.delete(redraw)
    }
  }, [])
  shared ??= loadIcons(() => waiting.forEach((callback) => callback()))
  return shared
}
