import { useState } from 'react'
import { useHotkeys } from './useHotkeys'

/** What surrounds the map: Tab swaps it for the scoreboard, H leaves the map alone on the screen. */
export function usePanels() {
  const [board, setBoard] = useState(false)
  const [bare, setBare] = useState(false)
  const toggleBoard = () => setBoard((value) => !value)

  useHotkeys({
    Tab: toggleBoard,
    KeyH: () => {
      setBoard(false)
      setBare((value) => !value)
    },
  })

  return { board, bare, toggleBoard }
}
