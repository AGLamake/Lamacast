import type { ReactNode } from 'react'

/**
 * A list with the newest line at the bottom that stays scrolled there. The reversed box counts its
 * scroll from the bottom, so the browser keeps the place by itself, also after a resize.
 */
export function Newest({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-0 flex-col-reverse overflow-y-auto text-sm">
      <ul className="flex flex-col gap-1">{children}</ul>
    </div>
  )
}
