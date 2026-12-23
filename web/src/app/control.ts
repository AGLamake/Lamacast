/** The control socket of the desktop app: what the core says and how to reach it. */

export interface ConnectionInfo {
  id: string
  name: string
  kind: 'rcon' | 'crcon'
  address: string
  /** Given by someone else: it cannot be edited or exported. */
  imported: boolean
  /** When it stops working, in Unix milliseconds. */
  expires: number | null
  expired: boolean
}

/** What the form sends; a blank secret keeps the saved one. */
export interface ConnectionFields {
  id?: string
  name: string
  kind: 'rcon' | 'crcon'
  address: string
  secret: string
}

export interface RecordingInfo {
  name: string
  size: number
  modified: number
}

export interface LiveStatus {
  name: string
  state: 'connecting' | 'live' | 'ended'
  session?: number
  connection?: string | null
  reason?: string | null
}

export interface Status {
  live: LiveStatus | null
  recording: { name: string; started: number } | null
}

/** Where the core is and the token of this start; the window opens the page with `?app#token=`. */
export interface AppLink {
  host: string
  secure: boolean
  token: string
}

export function appLink(
  location: Pick<Location, 'search' | 'hash' | 'host' | 'protocol'>,
): AppLink | null {
  if (!new URLSearchParams(location.search).has('app')) return null
  const token = new URLSearchParams(location.hash.replace(/^#/, '')).get('token') ?? ''
  return { host: location.host, secure: location.protocol === 'https:', token }
}

export function socketUrl(link: AppLink, path: 'control' | 'stream'): URL {
  const url = new URL(`${link.secure ? 'wss' : 'ws'}://${link.host}/${path}`)
  url.searchParams.set('token', link.token)
  return url
}

export function recordingUrl(link: AppLink, name: string): URL {
  const url = new URL(`${link.secure ? 'https' : 'http'}://${link.host}/recordings/`)
  url.pathname += encodeURIComponent(name)
  url.searchParams.set('token', link.token)
  return url
}
