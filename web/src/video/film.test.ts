import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { ActiveTimeline } from '../analysis/active'
import { SpawnTimeline } from '../analysis/spawns'
import { DEFAULT_DISPLAY } from '../map/display'
import type { Icons } from '../map/icons'
import type { Viewpoint } from '../map/MapView'
import { RecordingCtx } from '../map/testing'
import { type Frame, RecordingReader } from '../recording'
import { SCREEN, type Shot, startFilm } from './film'

vi.mock('../map/useMapImage', () => ({ loadMapImage: () => Promise.resolve(null) }))

const FIXTURES = resolve(dirname(fileURLToPath(import.meta.url)), '../../../tests/fixtures/lcast')
const noIcons: Icons = { get: () => null, tinted: () => null }

async function shotOf(over: Partial<Shot> = {}): Promise<Shot> {
  return {
    reader: await RecordingReader.open(readFileSync(resolve(FIXTURES, 'warfare.lcast'))),
    view: null,
    display: DEFAULT_DISPLAY,
    selected: null,
    language: 'en',
    icons: noIcons,
    spawns: new SpawnTimeline([]),
    active: new ActiveTimeline([]),
    deaths: [],
    ...over,
  }
}

async function drawn(shot: Shot, time: number, from = 0, speed = 1): Promise<RecordingCtx> {
  const ctx = new RecordingCtx()
  await startFilm(shot, { from, to: 61_000, speed })(ctx, time)
  return ctx
}

/** Someone who is on the map in the first frame. */
async function someone(shot: Shot): Promise<{ frame: Frame; id: string; x: number; y: number }> {
  const frame = (await shot.reader.frameAt(0))!
  const player = frame.players.find(({ pos }) => pos)!
  return { frame, id: player.id, x: player.pos![0], y: player.pos![1] }
}

describe('startFilm', () => {
  it('shows the score and the time of the moment', async () => {
    const shot = await shotOf()
    expect((await drawn(shot, 0)).texts).toEqual(expect.arrayContaining(['0 – 2', '0:00:00']))
    expect((await drawn(shot, 61_000)).texts).toEqual(expect.arrayContaining(['2 – 2', '0:01:01']))
  })

  it('fills the whole picture', async () => {
    const { rects } = await drawn(await shotOf(), 0)
    expect(rects).toContainEqual({
      x: 0,
      y: 0,
      w: SCREEN.width,
      h: SCREEN.height,
      color: '#1b212a',
    })
  })

  it('keeps the camera of the viewer', async () => {
    const view: Viewpoint = { x: 20_000, y: -10_000, zoom: 3, following: false }
    const { rects } = await drawn(await shotOf({ view }), 0)
    const scale = (3 * SCREEN.height) / 200_000
    expect(rects[0].w).toBeCloseTo(200_000 * scale)
    expect(rects[0].x).toBeCloseTo(SCREEN.width / 2 - 120_000 * scale)
    expect(rects[0].y).toBeCloseTo(SCREEN.height / 2 - 90_000 * scale)
  })

  it('follows the selected player', async () => {
    const shot = await shotOf()
    const { id } = await someone(shot)
    const view: Viewpoint = { x: 0, y: 0, zoom: 6, following: true }
    const { arcs } = await drawn({ ...shot, view, selected: id }, 0)
    expect(arcs.at(-1)).toMatchObject({ x: SCREEN.width / 2, y: SCREEN.height / 2 })
  })

  it('shows the deaths since the start of the segment, fading at the pace of the video', async () => {
    const death = { t: 4000, side: 'axis' as const, x: 0, y: 0, from: null }
    const shot = await shotOf({ deaths: [death] })
    const crosses = async (time: number, from: number, speed: number) =>
      (await drawn(shot, time, from, speed)).strokes.filter(({ color }) => color === '#ff6a5c')
    expect(await crosses(4100, 0, 1)).toHaveLength(1)
    expect(await crosses(4100, 4050, 1)).toHaveLength(0)
    expect(await crosses(8000, 0, 1)).toHaveLength(0)
    expect(await crosses(8000, 0, 8)).toHaveLength(1)
  })
})
