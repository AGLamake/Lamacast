import { DEATH_MS } from '../map/scene'
import type { KillLine } from '../panels/feed'
import type { Frame } from '../recording'
import { type Death, deathsBetween, fadingAt, findDeaths } from './deaths'

type Place = [number, number, number] | null

function frame(t: number, places: Record<string, Place>, map = 'foy_warfare'): Frame {
  const players = Object.entries(places).map(([id, pos]) => ({ id, side: 'allies', pos }))
  return { t, session: { map }, players } as unknown as Frame
}

function kill(t: number, killer = 'a', victim = 'b'): KillLine {
  return {
    t,
    killer: { id: killer, name: killer, side: 'allies' },
    victim: { id: victim, name: victim, side: 'axis' },
    weapon: 'M1 GARAND',
    teamKill: false,
  }
}

async function* stream(...frames: Frame[]) {
  yield* frames
}

describe('deathsBetween', () => {
  const before = frame(1000, { a: [0, 0, 0], b: [1000, 0, 0] })
  const after = frame(2000, { a: [0, 200, 0], b: [2000, 0, 0] })

  it('puts both where they were at the moment of the kill', () => {
    expect(deathsBetween([kill(1500)], before, after)).toEqual([
      { t: 1500, side: 'axis', x: 1500, y: 0, from: { x: 0, y: 100 } },
    ])
  })

  it('takes the last place of a victim who is gone by the next frame', () => {
    const gone = frame(2000, { a: [0, 0, 0], b: null })
    expect(deathsBetween([kill(1500)], before, gone)[0]).toMatchObject({ x: 1000, y: 0 })
  })

  it('has no line without a killer on the map, or for a suicide', () => {
    const alone = frame(1000, { a: null, b: [1000, 0, 0] })
    expect(deathsBetween([kill(1500)], alone, after)[0].from).toBeNull()
    expect(deathsBetween([kill(1500, 'b')], before, after)[0].from).toBeNull()
  })

  it('leaves out a victim without a place, and a change of map', () => {
    expect(deathsBetween([kill(1500, 'a', 'c')], before, after)).toEqual([])
    const next = frame(2000, { a: [0, 0, 0], b: [0, 0, 0] }, 'smdm_warfare')
    expect(deathsBetween([kill(1500)], before, next)).toEqual([])
  })
})

describe('findDeaths', () => {
  it('places each kill between the frames around it, once', async () => {
    const places = { a: [0, 0, 0] as Place, b: [100, 0, 0] as Place }
    const frames = stream(frame(0, places), frame(1000, places), frame(2000, places))
    const deaths = await findDeaths([kill(400), kill(1000), kill(1001), kill(9000)], frames)
    expect(deaths.map((death) => death.t)).toEqual([400, 1000, 1001])
  })
})

describe('fadingAt', () => {
  const death = (t: number): Death => ({ t, side: 'axis', x: 0, y: 0, from: null })
  const ages = (...args: Parameters<typeof fadingAt>) => fadingAt(...args).map(({ age }) => age)

  it('shows a death from its moment until it has faded', () => {
    expect(ages([death(5000)], 4999)).toEqual([])
    expect(ages([death(5000)], 5000)).toEqual([0])
    expect(ages([death(5000)], 5600)).toEqual([600])
    expect(ages([death(5000)], 5000 + DEATH_MS)).toEqual([])
  })

  it('shows nothing from before a seek, only what happens after it', () => {
    const deaths = [death(5000), death(6500)]
    expect(ages(deaths, 6000, 6000)).toEqual([])
    expect(ages(deaths, 6600, 6000)).toEqual([100])
  })

  it('fades as slowly at a higher speed', () => {
    expect(ages([death(5000)], 5000 + 16_000, 0, 32)).toEqual([500])
  })
})
