import { MODES, findLayer, findMap, layers, layersOf, maps, objectivesOf } from './index'

describe('catalog', () => {
  it('has layers in all four modes', () => {
    for (const mode of MODES) expect(layersOf(mode).length).toBeGreaterThan(0)
    expect(layers).toHaveLength(165)
  })

  it('has a map for every layer', () => {
    for (const layer of layers) expect(findMap(layer.map), layer.id).toBeDefined()
    expect(maps.length).toBeGreaterThan(15)
  })

  it('finds a layer by the id the server reports, in any case', () => {
    const layer = layersOf('offensive')[0]
    expect(findLayer(layer.id.toUpperCase())).toBe(layer)
    expect(findLayer('nowhere')).toBeUndefined()
  })

  it('has the points of each mode', () => {
    const count = (mode: (typeof MODES)[number]) => objectivesOf(layersOf(mode)[0]).length
    expect([count('warfare'), count('offensive'), count('skirmish'), count('conquest')]).toEqual([
      15, 15, 1, 5,
    ])
  })
})
