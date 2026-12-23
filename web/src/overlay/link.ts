/** The link of an overlay: the page, its options and the stream it follows. */

import type { OverlayKind } from './options'

export interface Stream {
  /** The stream of another server; null is the one of the server that serves the page. */
  address: string | null
  token: string
}

/** A stream address as `lamacast serve` prints it, with the token apart. */
export function parseStream(text: string): Stream | null {
  let url: URL
  try {
    url = new URL(text.trim())
  } catch {
    return null
  }
  if (url.protocol !== 'ws:' && url.protocol !== 'wss:') return null
  const token = url.searchParams.get('token') ?? ''
  url.searchParams.delete('token')
  return { address: url.href, token }
}

/**
 * `page` is the address of this interface without query and fragment. A `sample` link draws a
 * made up match, for the preview. The token goes into the fragment, which no server logs.
 */
export function overlayLink(
  page: string,
  kind: OverlayKind,
  options: URLSearchParams,
  stream: Stream | 'sample',
): string {
  const query = [`overlay=${kind}`]
  if (stream === 'sample') query.push('sample')
  else if (stream.address === null) query.push('live')
  else query.push(`stream=${encodeURIComponent(stream.address)}`)
  if (options.size > 0) query.push(options.toString())
  const token = stream === 'sample' ? '' : stream.token
  return `${page}?${query.join('&')}${token ? `#token=${encodeURIComponent(token)}` : ''}`
}
