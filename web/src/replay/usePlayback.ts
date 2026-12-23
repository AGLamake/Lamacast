import { useCallback, useEffect, useRef, useState } from 'react'
import { advance } from './playback'

/**
 * Play and pause with a speed; the replay moves `time` through `setTime` on every frame.
 * `since` is where the match has been watched from without a jump or a change of speed.
 */
export function usePlayback(duration: number, time: number, setTime: (t: number) => void) {
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [since, setSince] = useState(0)
  const now = useRef(time)

  useEffect(() => {
    now.current = time
  }, [time])

  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    let id = 0
    const tick = (at: number) => {
      const step = advance(now.current, at - last, speed, duration)
      last = at
      now.current = step.time
      setTime(step.time)
      if (step.ended) setPlaying(false)
      else id = requestAnimationFrame(tick)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [playing, speed, duration, setTime])

  const seek = useCallback(
    (t: number) => {
      now.current = t
      setTime(t)
      setSince(t)
    },
    [setTime],
  )

  const skip = useCallback(
    (ms: number) => seek(Math.min(duration, Math.max(0, now.current + ms))),
    [duration, seek],
  )

  const toggle = useCallback(() => {
    if (!playing && now.current >= duration) seek(0)
    setPlaying(!playing)
  }, [playing, duration, seek])

  const changeSpeed = useCallback((value: number) => {
    setSpeed(value)
    setSince(now.current)
  }, [])

  return { playing, speed, since, setSpeed: changeSpeed, seek, skip, toggle }
}
