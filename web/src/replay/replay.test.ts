// @vitest-environment node
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { RecordingReader, type Frame } from '../recording'
import type { KillLine } from '../panels/feed'
import { binKills, scoreMarks } from './marks'
import { advance } from './playback'

const LCAST = resolve(dirname(fileURLToPath(import.meta.url)), '../../../tests/fixtures/lcast')
const open = async (name: string) =>
  RecordingReader.open(new Uint8Array(readFileSync(resolve(LCAST, name))))

function kill(t: number, teamKill = false): KillLine {
  const who = { id: 'x', name: 'x', side: 'allies' as const }
  return { t, killer: who, victim: who, weapon: 'M1 GARAND', teamKill }
}

async function* framesOf(rows: [number, number, number, string?, string?][]) {
  for (const [t, allies, axis, mode = 'warfare', map = 'foy_warfare'] of rows) {
    const session = { allied_score: allies, axis_score: axis, mode, map }
    yield { t, session, players: [] } as unknown as Frame
  }
}

describe('advance', () => {
  it('moves by the real time at the chosen speed', () => {
    expect(advance(1000, 16, 8, 60_000)).toEqual({ time: 1128, ended: false })
  })

  it('stops at the end of the match', () => {
    expect(advance(59_900, 100, 4, 60_000)).toEqual({ time: 60_000, ended: true })
  })

  it('does not jump after a long pause between frames', () => {
    expect(advance(0, 30_000, 1, 600_000).time).toBe(250)
  })

  it('never goes back on a clock that ran backwards', () => {
    expect(advance(500, -40, 2, 60_000).time).toBe(500)
  })
})

describe('binKills', () => {
  it('groups kills into slices of the match and keeps the first time of each', () => {
    const bins = binKills([kill(1000), kill(2000, true), kill(59_000)], 60_000, 6)
    expect(bins).toEqual([
      { t: 1000, count: 2, teamKills: 1 },
      { t: 59_000, count: 1, teamKills: 0 },
    ])
  })

  it('puts a kill at the very end into the last slice', () => {
    expect(binKills([kill(60_000)], 60_000, 6)).toEqual([{ t: 60_000, count: 1, teamKills: 0 }])
  })

  it('copes with a match of no length', () => {
    expect(binKills([kill(0)], 0, 6)).toHaveLength(1)
  })
})

describe('scoreMarks', () => {
  it('marks the frame where the score changed, with the side that gained', async () => {
    const marks = await scoreMarks(
      framesOf([
        [0, 2, 2],
        [1000, 2, 2],
        [2000, 3, 2],
        [3000, 3, 1],
        [4000, 3, 2],
      ]),
    )
    expect(marks).toEqual([
      { t: 2000, allies: 3, axis: 2, gained: 'allies' },
      { t: 3000, allies: 3, axis: 1, gained: 'none' },
      { t: 4000, allies: 3, axis: 2, gained: 'axis' },
    ])
  })

  it('ignores modes whose score ticks all the time, and a change of map', async () => {
    expect(
      await scoreMarks(
        framesOf([
          [0, 0, 0, 'skirmish'],
          [1000, 5, 0, 'skirmish'],
        ]),
      ),
    ).toEqual([])
    expect(
      await scoreMarks(
        framesOf([
          [0, 2, 2, 'warfare', 'foy_warfare'],
          [1000, 3, 2, 'warfare', 'smdm_warfare'],
        ]),
      ),
    ).toEqual([])
  })

  it('finds the point changes of the shared recording', async () => {
    const marks = await scoreMarks((await open('warfare.lcast')).frames())
    expect(marks.map((mark) => [mark.t, mark.allies, mark.gained])).toEqual([
      [25_000, 1, 'allies'],
      [50_000, 2, 'allies'],
    ])
  })
})

describe('seeking', () => {
  it('lands on any moment of the recording within a second', async () => {
    const reader = await open('warfare.lcast')
    const started = performance.now()
    for (const t of [61_000, 0, 33_000, 12_000, 45_500]) {
      const frame = await reader.frameAt(t)
      expect(frame!.t).toBeLessThanOrEqual(t)
    }
    expect(performance.now() - started).toBeLessThan(1000)
  })
})
