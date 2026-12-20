import { useCallback, useEffect, useReducer, useState } from 'react'
import type { Json } from '../recording/types'
import { INITIAL, closed, receive, type StreamState } from './stream'

type Action =
  { kind: 'message'; message: Json; now: number } | { kind: 'closed' } | { kind: 'reset' }

function reduce(state: StreamState, action: Action): StreamState {
  if (action.kind === 'reset') return INITIAL
  if (action.kind === 'closed') return closed(state)
  return receive(state, action.message, action.now)
}

export type OpenSocket = (url: URL) => WebSocket

const openSocket: OpenSocket = (url) => new WebSocket(url)

function parse(data: unknown): Json | null {
  if (typeof data !== 'string') return null
  try {
    const value: unknown = JSON.parse(data)
    return typeof value === 'object' && value !== null ? (value as Json) : null
  } catch {
    return null
  }
}

/** Follows the stream at `url`; `retry` connects again after the stream was lost. */
export function useStream(url: URL, open: OpenSocket = openSocket) {
  const [state, dispatch] = useReducer(reduce, INITIAL)
  const [attempt, setAttempt] = useState(0)
  const address = url.href

  useEffect(() => {
    dispatch({ kind: 'reset' })
    const socket = open(new URL(address))
    socket.onmessage = (event: MessageEvent) => {
      const message = parse(event.data)
      if (message) dispatch({ kind: 'message', message, now: performance.now() })
    }
    socket.onclose = () => dispatch({ kind: 'closed' })
    return () => {
      socket.onmessage = null
      socket.onclose = null
      socket.close()
    }
  }, [address, attempt, open])

  const retry = useCallback(() => setAttempt((value) => value + 1), [])
  return { state, retry }
}

/** `performance.now()` on every animation frame while `running`. */
export function useNow(running: boolean): number {
  const [now, setNow] = useState(() => performance.now())
  useEffect(() => {
    if (!running) return
    let id = 0
    const tick = (at: number) => {
      setNow(at)
      id = requestAnimationFrame(tick)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [running])
  return now
}
