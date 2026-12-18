import { useCallback, useState } from 'react'
import type { RecordingReader } from '../recording'
import { type FailReason, LoadError, readFromFile, readFromUrl } from './source'

export type Loaded =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'ready'; reader: RecordingReader; name: string }
  | { status: 'error'; reason: FailReason }

/** Opens one recording at a time, from a file on disk or from an address. */
export function useRecording() {
  const [loaded, setLoaded] = useState<Loaded>({ status: 'idle' })

  const run = useCallback(async (name: string, load: () => Promise<RecordingReader>) => {
    setLoaded({ status: 'loading' })
    try {
      setLoaded({ status: 'ready', reader: await load(), name })
    } catch (error) {
      setLoaded({ status: 'error', reason: error instanceof LoadError ? error.reason : 'format' })
    }
  }, [])

  const openFile = useCallback((file: File) => run(file.name, () => readFromFile(file)), [run])
  const openUrl = useCallback(
    (url: URL) => run(url.pathname.split('/').pop() || url.host, () => readFromUrl(url)),
    [run],
  )
  const close = useCallback(() => setLoaded({ status: 'idle' }), [])
  const fail = useCallback((reason: FailReason) => setLoaded({ status: 'error', reason }), [])

  return { loaded, openFile, openUrl, close, fail }
}
