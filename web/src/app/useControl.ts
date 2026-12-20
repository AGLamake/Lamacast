import { useCallback, useEffect, useRef, useState } from 'react'
import type { OpenSocket } from '../live/useStream'
import type { Status } from './control'

export type Link = 'connecting' | 'open' | 'lost'

interface Pending {
  resolve: (value: unknown) => void
  reject: (error: Error) => void
}

const openSocket: OpenSocket = (url) => new WebSocket(url)

/** The control socket: the status the core reports and `ask`, which resolves with the reply. */
export function useControl(url: URL, open: OpenSocket = openSocket) {
  const [link, setLink] = useState<Link>('connecting')
  const [status, setStatus] = useState<Status | null>(null)
  const socket = useRef<WebSocket | null>(null)
  const pending = useRef(new Map<number, Pending>())
  const next = useRef(0)
  const address = url.href

  useEffect(() => {
    const waiting = pending.current
    const opened = open(new URL(address))
    socket.current = opened
    opened.onmessage = (event: MessageEvent) => {
      const message = JSON.parse(String(event.data)) as Record<string, unknown>
      if (message.type === 'status') {
        setStatus(message as unknown as Status)
        setLink('open')
        return
      }
      const request = waiting.get(Number(message.id))
      waiting.delete(Number(message.id))
      if (!request) return
      if (typeof message.error === 'string') request.reject(new Error(message.error))
      else request.resolve(message.result)
    }
    opened.onclose = () => {
      setLink('lost')
      for (const request of waiting.values()) request.reject(new Error('lost'))
      waiting.clear()
    }
    return () => {
      opened.onmessage = null
      opened.onclose = null
      opened.close()
    }
  }, [address, open])

  const ask = useCallback(<T = unknown>(op: string, fields: Record<string, unknown> = {}) => {
    const id = ++next.current
    return new Promise<T>((resolve, reject) => {
      pending.current.set(id, { resolve: resolve as (value: unknown) => void, reject })
      socket.current?.send(JSON.stringify({ id, op, ...fields }))
    })
  }, [])

  return { link, status, ask }
}
