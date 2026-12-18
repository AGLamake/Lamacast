import { useCallback, useEffect, useRef, useState } from 'react'
import { advance } from './playback'

/** Play and pause with a speed; the replay moves `time` through `setTime` on every frame. */
export function usePlayback(duration: number, time: number, setTime: (t: number) => void) {
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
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

  const toggle = useCallback(() => {
    if (!playing && now.current >= duration) setTime(0)
    setPlaying(!playing)
  }, [playing, duration, setTime])

  return { playing, speed, setSpeed, toggle }
}
