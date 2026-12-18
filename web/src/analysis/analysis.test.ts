// @vitest-environment node
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { RecordingReader } from '../recording'
import { buildSpawnTimeline } from './spawns'
import { kd, sidePlayers, squadStats, statsOf, type Stats } from './stats'
import { detectVehicles } from './vehicles'

const LCAST = resolve(dirname(fileURLToPath(import.meta.url)), '../../../tests/fixtures/lcast')
const open = async (name: string) =>
  RecordingReader.open(new Uint8Array(readFileSync(resolve(LCAST, name))))
const stored = JSON.parse(readFileSync(resolve(LCAST, 'field_analysis.json'), 'utf-8')) as {
  spawns: Record<string, unknown[]>
  vehicles: Record<string, unknown[]>
}
const byText = (a: unknown, b: unknown) => JSON.stringify(a).localeCompare(JSON.stringify(b))

describe('the field recording', () => {
  it('gives the same spawn points as the Python analysis', async () => {
    const timeline = await buildSpawnTimeline((await open('field.lcast')).frames())
    for (const [second, expected] of Object.entries(stored.spawns)) {
      const found = timeline
        .at(Number(second) * 1000)
        .map((s) => [Math.round(s.x), Math.round(s.y), s.side, s.kind, s.count])
        .sort(byText)
      expect(found, `at ${second} s`).toEqual(expected)
    }
  })

  it('gives the same vehicles as the Python analysis', async () => {
    const frames: Awaited<ReturnType<RecordingReader['frameAt']>>[] = []
    for await (const frame of (await open('field.lcast')).frames()) frames.push(frame)
    for (const [second, expected] of Object.entries(stored.vehicles)) {
      const found = detectVehicles(frames[Number(second)]!.players)
        .map((v) => [v.x, v.y, v.kind, v.crew.length])
        .sort(byText)
      expect(found, `at ${second} s`).toEqual(expected)
    }
  })

  it('shows a garrison that is taken by the enemy, and an armored crew that splits up', async () => {
    const timeline = await buildSpawnTimeline((await open('field.lcast')).frames())
    expect(timeline.at(29_000).map((s) => s.kind)).toContain('garrison')
    expect(timeline.at(61_000).map((s) => s.kind)).not.toContain('garrison')
    const reader = await open('field.lcast')
    expect(detectVehicles((await reader.frameAt(41_000))!.players)).toEqual([])
    expect(detectVehicles((await reader.frameAt(10_000))!.players)[0].kind).toBe('armor')
  })

  it('answers the same for any order of asking', async () => {
    const timeline = await buildSpawnTimeline((await open('field.lcast')).frames())
    const forward = [10, 29, 45, 61].map((s) => timeline.at(s * 1000))
    const backward = [61, 45, 29, 10].map((s) => timeline.at(s * 1000)).reverse()
    expect(backward).toEqual(forward)
  })
})

describe('the scoreboard numbers', () => {
  const row = (s: Stats) => [
    s.size,
    s.kills,
    s.deaths,
    s.teamKills,
    s.combat,
    s.offense,
    s.defense,
    s.support,
    Math.round(kd(s) * 10_000) / 10_000,
  ]

  it('add up like the Python analysis', async () => {
    const reader = await open('field.lcast')
    const frame = (await reader.frameAt(10_000))!
    const expected = (
      stored as unknown as {
        stats: { sides: Record<string, unknown>; squads: Record<string, Record<string, unknown>> }
      }
    ).stats
    for (const side of ['allies', 'axis'] as const) {
      expect(row(statsOf(sidePlayers(frame.players, side)))).toEqual(expected.sides[side])
      const squads = Object.fromEntries(
        [...squadStats(frame.players, side)]
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([unit, s]) => [unit, row(s)]),
      )
      expect(squads).toEqual(expected.squads[side])
    }
  })
})
