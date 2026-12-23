import type { StreamState } from '../live/stream'

/**
 * The rule against ghosting: a live stream with both teams as they are now is never drawn, as
 * whoever watches the broadcast would see it too. The server cuts the streams it may draw.
 */
export function givesAway({ source, view }: StreamState): boolean {
  return source === 'live' && view === 'admin'
}
