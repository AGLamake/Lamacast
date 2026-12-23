import { frameTimes, parseClock, problemOf, videoName } from './segment'

describe('parseClock', () => {
  it.each([
    ['1:02:03', 3_723_000],
    ['2:05', 125_000],
    [' 45 ', 45_000],
  ])('reads %s', (text, ms) => expect(parseClock(text)).toBe(ms))

  it.each(['', 'soon', '1:', '-5', '1:2:3:4'])('refuses "%s"', (text) =>
    expect(parseClock(text)).toBeNull(),
  )
})

describe('frameTimes', () => {
  it('covers the segment from its start up to its end', () => {
    const times = frameTimes({ from: 5000, to: 7000, speed: 1 })
    expect(times).toHaveLength(60)
    expect(times[0]).toBe(5000)
    expect(times[30]).toBe(6000)
    expect(times.at(-1)).toBeLessThan(7000)
  })

  it('takes fewer frames at a higher speed', () => {
    const times = frameTimes({ from: 0, to: 60_000, speed: 4 })
    expect(times).toHaveLength(450)
    expect(times[30]).toBe(4000)
  })
})

describe('problemOf', () => {
  const hour = 3_600_000

  it('accepts a segment up to the very end of the match', () => {
    expect(problemOf({ from: 0, to: 61_000, speed: 1 }, 61_000)).toBeNull()
  })

  it.each([
    [5000, 5000],
    [6000, 5000],
    [0, 62_000],
    [NaN, 5000],
    [0, NaN],
  ])('refuses %d to %d in a match of 61 seconds', (from, to) => {
    expect(problemOf({ from, to, speed: 1 }, 61_000)).toBe('range')
  })

  it('limits the length of the video, not of the segment', () => {
    expect(problemOf({ from: 0, to: hour, speed: 1 }, hour)).toBe('tooLong')
    expect(problemOf({ from: 0, to: hour, speed: 8 }, hour)).toBeNull()
  })
})

it('names the file after the recording and the segment', () => {
  const segment = { from: 65_000, to: 3_600_000, speed: 1 }
  expect(videoName('foy.lcast', segment, 'mp4')).toBe('foy 0-01-05 - 1-00-00.mp4')
})
