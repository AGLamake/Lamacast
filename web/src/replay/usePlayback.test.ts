import { act, renderHook } from '@testing-library/react'
import { useState } from 'react'
import { usePlayback } from './usePlayback'

function setup(start = 0) {
  return renderHook(() => {
    const [time, setTime] = useState(start)
    return { time, setTime, ...usePlayback(60_000, time, setTime) }
  }).result
}

describe('usePlayback', () => {
  it('counts the match as watched from the moment of a seek', () => {
    const playback = setup()
    act(() => playback.current.seek(30_000))
    expect(playback.current).toMatchObject({ time: 30_000, since: 30_000 })
    act(() => playback.current.seek(10_000))
    expect(playback.current).toMatchObject({ time: 10_000, since: 10_000 })
  })

  it('skips within the match, and a skip counts as a seek', () => {
    const playback = setup(30_000)
    act(() => {
      playback.current.skip(10_000)
      playback.current.skip(10_000)
    })
    expect(playback.current).toMatchObject({ time: 50_000, since: 50_000 })
    act(() => playback.current.skip(20_000))
    expect(playback.current.time).toBe(60_000)
    act(() => playback.current.skip(-90_000))
    expect(playback.current).toMatchObject({ time: 0, since: 0 })
  })

  it('starts counting again when the speed changes', () => {
    const playback = setup()
    act(() => playback.current.setTime(5000))
    expect(playback.current.since).toBe(0)
    act(() => playback.current.setSpeed(32))
    expect(playback.current).toMatchObject({ speed: 32, since: 5000 })
  })

  it('goes back to the start when played again from the end', () => {
    const playback = setup(60_000)
    act(() => playback.current.seek(60_000))
    act(() => playback.current.toggle())
    expect(playback.current).toMatchObject({ time: 0, since: 0, playing: true })
    act(() => playback.current.toggle())
  })
})
