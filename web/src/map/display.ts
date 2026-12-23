import { useEffect, useState } from 'react'
import { ALL_VISIBLE, type Colors, SIDE_COLORS, type Visible } from './scene'

const STORAGE_KEY = 'lamacast.display'

/** How the viewer likes the map: what is shown and the colours of the sides. */
export interface Display {
  visible: Visible
  colors: Colors
}

export const DEFAULT_DISPLAY: Display = { visible: ALL_VISIBLE, colors: SIDE_COLORS }

/** Saved settings over the defaults; anything missing or odd in them is left at its default. */
export function parseDisplay(saved: string | null): Display {
  let stored: { visible?: Record<string, unknown>; colors?: Record<string, unknown> } | null
  try {
    stored = JSON.parse(saved ?? 'null') as typeof stored
  } catch {
    stored = null
  }
  const pick = <T extends object>(defaults: T, from: unknown, fits: (value: unknown) => boolean) =>
    Object.fromEntries(
      Object.entries(defaults).map(([key, value]) => {
        const own = (from as Record<string, unknown> | undefined)?.[key]
        return [key, fits(own) ? own : value]
      }),
    ) as T
  return {
    visible: pick(ALL_VISIBLE, stored?.visible, (value) => typeof value === 'boolean'),
    colors: pick(SIDE_COLORS, stored?.colors, (value) => /^#[0-9a-f]{6}$/i.test(String(value))),
  }
}

/** The settings of the map, kept in this browser; the panels take the colours from CSS. */
export function useDisplay() {
  const [display, setDisplay] = useState(() => parseDisplay(localStorage.getItem(STORAGE_KEY)))
  const { allies, axis } = display.colors

  useEffect(() => {
    const { style } = document.documentElement
    style.setProperty('--color-allies', allies)
    style.setProperty('--color-axis', axis)
  }, [allies, axis])

  function change(next: Display) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
    setDisplay(next)
  }

  return [display, change] as const
}
