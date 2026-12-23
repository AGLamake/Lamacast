import { useState } from 'react'
import { useFullscreen } from './useFullscreen'
import { useHotkeys } from './useHotkeys'

/**
 * What surrounds the map: Tab swaps it for the scoreboard, H leaves the map alone, F puts it on the
 * whole screen with the timeline.
 */
export function usePanels() {
  const [board, setBoard] = useState(false)
  const [bare, setBare] = useState(false)
  const { root, full, toggle: toggleFull } = useFullscreen()
  const toggleBoard = () => setBoard((value) => !value)

  useHotkeys({
    Tab: toggleBoard,
    KeyH: () => {
      setBoard(false)
      setBare((value) => !value)
    },
    ...(toggleFull && { KeyF: toggleFull }),
  })

  let layout = 'flex h-full min-h-0 flex-col gap-3'
  if (full) layout += ' bg-ink p-3'
  if (bare) layout = 'fixed inset-0 z-20 flex flex-col bg-ink'

  return { root, layout, board, bare, mapOnly: bare || full, toggleBoard, toggleFull }
}
