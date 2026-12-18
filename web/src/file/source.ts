import { RecordingError, RecordingReader, RecordingVersionError } from '../recording'

export type FailReason = 'url' | 'network' | 'http' | 'version' | 'format'

/** Why a recording could not be opened; `reason` picks the message shown to the user. */
export class LoadError extends Error {
  constructor(readonly reason: FailReason) {
    super(reason)
    this.name = 'LoadError'
  }
}

/**
 * The address in `?url=`, or null when there is none. Only http and https are fetched; a
 * relative address is taken from the page it is on.
 */
export function recordingUrl(search: string, base: string): URL | null {
  const value = new URLSearchParams(search).get('url')
  if (!value) return null
  try {
    const url = new URL(value, base)
    return url.protocol === 'https:' || url.protocol === 'http:' ? url : null
  } catch {
    return null
  }
}

async function open(source: Blob): Promise<RecordingReader> {
  try {
    return await RecordingReader.open(source)
  } catch (error) {
    if (error instanceof RecordingVersionError) throw new LoadError('version')
    if (error instanceof RecordingError) throw new LoadError('format')
    throw error
  }
}

/** A recording chosen on this computer. It is read in the browser and goes nowhere. */
export function readFromFile(file: File): Promise<RecordingReader> {
  return open(file)
}

export async function readFromUrl(
  url: URL,
  fetcher: typeof fetch = (input, init) => fetch(input, init),
): Promise<RecordingReader> {
  let response: Response
  try {
    response = await fetcher(url, { credentials: 'omit', referrerPolicy: 'no-referrer' })
  } catch {
    throw new LoadError('network')
  }
  if (!response.ok) throw new LoadError('http')
  return open(await response.blob())
}
