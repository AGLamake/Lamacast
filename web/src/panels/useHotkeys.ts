import { useEffect } from 'react'

const FIELDS = 'input:not([type=range], [type=checkbox]), textarea, select, [contenteditable]'

/** Runs an action by `KeyboardEvent.code`, so letters work in any layout. Typing in a field is left alone. */
export function useHotkeys(actions: Record<string, () => void>) {
  useEffect(() => {
    function press(event: KeyboardEvent) {
      const action = actions[event.code]
      if (!action || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return
      if (event.target instanceof Element && event.target.closest(FIELDS)) return
      event.preventDefault()
      if (!event.repeat) action()
    }
    window.addEventListener('keydown', press)
    return () => window.removeEventListener('keydown', press)
  }, [actions])
}
