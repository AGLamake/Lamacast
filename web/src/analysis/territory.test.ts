// @vitest-environment node
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { findLayer, findMap } from '../catalog'
import type { SessionRow } from '../recording'
import { territoryOf } from './territory'

const FILE = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../../../tests/fixtures/territory.json',
)
const cases = JSON.parse(readFileSync(FILE, 'utf-8')) as {
  layer: string
  score: [number, number]
  contested: number[]
  owners: string[]
}[]

const session = (allied: number, axis: number) =>
  ({ allied_score: allied, axis_score: axis }) as SessionRow

describe('territoryOf', () => {
  it('gives what the Python analysis gives for every layer and score', () => {
    expect(cases.length).toBeGreaterThan(1000)
    for (const c of cases) {
      const layer = findLayer(c.layer)!
      const found = territoryOf(layer, findMap(layer.map), session(...c.score))
      expect([c.layer, c.score, found.contested, found.owners]).toEqual([
        c.layer,
        c.score,
        c.contested,
        c.owners,
      ])
    }
  })
})
