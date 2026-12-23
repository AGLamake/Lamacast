import { useEffect, useRef, useState } from 'react'

/** Puts the element with `root` on the whole screen; `toggle` is missing where the browser cannot. */
export function useFullscreen() {
  const root = useRef<HTMLDivElement>(null)
  const [full, setFull] = useState(false)

  useEffect(() => {
    // Esc leaves the full screen without asking the page.
    const changed = () => setFull(document.fullscreenElement !== null)
    document.addEventListener('fullscreenchange', changed)
    return () => document.removeEventListener('fullscreenchange', changed)
  }, [])

  function toggle() {
    const done = document.fullscreenElement
      ? document.exitFullscreen()
      : root.current?.requestFullscreen()
    done?.catch(() => undefined)
  }

  return { root, full, toggle: document.fullscreenEnabled ? toggle : undefined }
}
