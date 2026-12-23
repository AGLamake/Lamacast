import { MODES, layersOf, objectivesOf } from '../catalog'
import { centeredCamera, zoomAt } from './camera'
import { drawMap } from './renderer'
import { ALL_VISIBLE, EMPTY_SCENE, type Scene } from './scene'
import { RecordingCtx, marker } from './testing'

const viewport = { width: 1000, height: 1000 }

function scene(over: Partial<Scene>): Scene {
  return { ...EMPTY_SCENE, ...over }
}

describe('drawMap', () => {
  it.each(MODES)('draws every point of a %s layer', (mode) => {
    for (const layer of layersOf(mode)) {
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, centeredCamera(viewport), scene({ layer }))
      expect(ctx.arcs, layer.id).toHaveLength(objectivesOf(layer).length)
    }
  })

  it('draws the points in the right place and size', () => {
    const layer = layersOf('skirmish')[0]
    const [point] = objectivesOf(layer)
    const ctx = new RecordingCtx()
    const camera = centeredCamera(viewport)
    drawMap(ctx, viewport, camera, scene({ layer }))
    expect(ctx.arcs[0].x).toBeCloseTo(500 + point.pos[0] * camera.scale)
    expect(ctx.arcs[0].y).toBeCloseTo(500 + point.pos[1] * camera.scale)
    expect(ctx.arcs[0].r).toBeCloseTo(point.radius * camera.scale)
  })

  it('tells apart the points of each side and those in contest', () => {
    const layer = layersOf('warfare')[0]
    const territory = {
      owners: ['allies', 'allies', 'none', 'axis', 'axis'] as const,
      contested: [2],
    }
    const activePoints = layer.layout.sectors.map((points) => points[1].id)
    const ctx = new RecordingCtx()
    const visible = { ...ALL_VISIBLE, territory: false, players: false }
    const shown = scene({ layer, territory, activePoints, visible })
    drawMap(ctx, viewport, centeredCamera(viewport), shown)
    expect(ctx.fills).toEqual(['#4da3ff', '#4da3ff', '#ff6a5c', '#ff6a5c'])
    const rings = ctx.strokes.filter((stroke) => stroke.color === '#000000')
    expect(rings.filter((ring) => ring.alpha === 1)).toHaveLength(2 * 1)
    expect(rings.filter((ring) => ring.alpha < 1)).toHaveLength(2 * 4)
  })

  it('shows the active point of a row by name, and pale variants of a row it does not know', () => {
    const layer = layersOf('warfare')[0]
    const [first, second] = layer.layout.sectors
    const activePoints = [first[2].id, null, null, null, null]
    const ctx = new RecordingCtx()
    const short = { ...layer, layout: { sectors: [first, second] } }
    drawMap(ctx, viewport, centeredCamera(viewport), scene({ layer: short, activePoints }))
    expect(ctx.arcs).toHaveLength(1 + second.length)
    expect(ctx.texts).toEqual([first[2].name.toUpperCase()])
    const rings = ctx.strokes.filter((stroke) => stroke.color === '#000000')
    expect(rings.filter((ring) => ring.alpha === 1)).toHaveLength(2)
    expect(rings.filter((ring) => ring.alpha < 0.5)).toHaveLength(2 * second.length)
  })

  it('draws no points without a layer, and clears the frame first', () => {
    const ctx = new RecordingCtx()
    drawMap(ctx, viewport, centeredCamera(viewport), EMPTY_SCENE)
    expect(ctx.arcs).toEqual([])
    expect(ctx.clears).toBe(1)
  })

  it('lays the picture out over the whole square', () => {
    const ctx = new RecordingCtx()
    const image = {} as CanvasImageSource
    drawMap(ctx, viewport, centeredCamera(viewport), scene({ image }))
    expect(ctx.images).toEqual([{ x: 0, y: 0, w: 1000, h: 1000 }])
  })

  it('cuts the picture to the squares people play on', () => {
    const cut = (orientation: Scene['orientation']) => {
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, centeredCamera(viewport), scene({ orientation }))
      return ctx.cut
    }
    expect(cut('horizontal')).toEqual({ x: 0, y: 200, w: 1000, h: 600 })
    expect(cut('vertical')).toEqual({ x: 200, y: 0, w: 600, h: 1000 })
  })

  it('draws a player marker for each player on the screen and skips those outside', () => {
    const ctx = new RecordingCtx()
    const markers = [
      marker({ id: '1' }),
      marker({ id: '2', x: 1000, y: 1000, side: 'axis' }),
      marker({ id: '3', x: 90_000, y: 90_000, side: 'none' }),
    ]
    const zoomed = zoomAt(centeredCamera(viewport), viewport, 500, 500, 20)
    drawMap(ctx, viewport, zoomed, scene({ markers }))
    expect(ctx.arcs).toHaveLength(2)
  })

  it('shows cell and point names only when zoomed in', () => {
    const layer = layersOf('warfare')[0]
    const far = new RecordingCtx()
    drawMap(far, viewport, centeredCamera(viewport), scene({ layer }))
    expect(far.texts).toEqual([])
    const near = new RecordingCtx()
    drawMap(
      near,
      viewport,
      zoomAt(centeredCamera(viewport), viewport, 500, 500, 3),
      scene({ layer }),
    )
    expect(near.texts).toContain('A3')
    expect(near.texts).toContain(objectivesOf(layer)[0].name.toUpperCase())
  })

  it('names the points in the language of the interface, or in English without a translation', () => {
    const layer = layersOf('warfare').find((candidate) => candidate.id === 'carentan_warfare')!
    const [first, ...others] = layer.layout.sectors[0]
    const made = { ...first, name: 'Nowhere Farm' }
    const ctx = new RecordingCtx()
    const near = zoomAt(centeredCamera(viewport), viewport, 500, 500, 3)
    const changed = { ...layer, layout: { sectors: [[made, ...others]] } }
    drawMap(ctx, viewport, near, scene({ layer: changed, language: 'ru' }))
    expect(ctx.texts).toContain('СТАРТ 502-Й')
    expect(ctx.texts).toContain('NOWHERE FARM')
  })

  it('swaps the playable band of the grid on vertical maps', () => {
    const horizontal = new RecordingCtx()
    const vertical = new RecordingCtx()
    const camera = zoomAt(centeredCamera(viewport), viewport, 500, 500, 3)
    drawMap(horizontal, viewport, camera, scene({ orientation: 'horizontal' }))
    drawMap(vertical, viewport, camera, scene({ orientation: 'vertical' }))
    expect(horizontal.texts).toContain('A3')
    expect(vertical.texts).toContain('C1')
    expect(vertical.texts).not.toContain('A3')
  })

  it('draws a hundred players in a fraction of a frame', () => {
    const markers = Array.from({ length: 100 }, (_, i) =>
      marker({
        id: String(i),
        x: i * 1000 - 50_000,
        y: i * 700 - 35_000,
        side: i % 2 ? 'allies' : 'axis',
      }),
    )
    const layer = layersOf('warfare')[0]
    const ctx = new RecordingCtx()
    const started = performance.now()
    for (let i = 0; i < 200; i++)
      drawMap(ctx, viewport, centeredCamera(viewport), scene({ layer, markers }))
    expect((performance.now() - started) / 200).toBeLessThan(2)
  })

  describe('players', () => {
    const image = {} as CanvasImageSource
    const icons = { get: () => image, tinted: () => image }
    const markers = [marker({ id: '1', name: 'Anna', role: 'Medic', unit: 'BAKER' })]
    const near = zoomAt(centeredCamera(viewport), viewport, 500, 500, 10)
    const far = centeredCamera(viewport)

    it('shows role icons when zoomed in, and plain dots when far away', () => {
      const close = new RecordingCtx()
      drawMap(close, viewport, near, scene({ markers, icons }))
      expect(close.images).toHaveLength(1)
      const wide = new RecordingCtx()
      drawMap(wide, viewport, far, scene({ markers, icons }))
      expect(wide.images).toHaveLength(0)
    })

    it('paints the role icon in the colour of the side', () => {
      const painted: string[] = []
      const tinted = (icon: string, color: string) => {
        painted.push(`${icon} ${color}`)
        return image
      }
      const both = [...markers, marker({ id: '2', role: 'Sniper', side: 'axis' })]
      const scenery = scene({ markers: both, icons: { get: () => image, tinted } })
      drawMap(new RecordingCtx(), viewport, near, scenery)
      expect(painted).toEqual(['medic #4da3ff', 'sniper #ff6a5c'])
    })

    it('takes the colours of the sides from the settings', () => {
      const ctx = new RecordingCtx()
      const colors = { allies: '#00ff00', axis: '#ffff00' }
      drawMap(ctx, viewport, far, scene({ markers, colors }))
      expect(ctx.fills).toContain('#00ff00')
      expect(ctx.fills).not.toContain('#4da3ff')
    })

    it('draws a dot while the icons are still loading, and for an unknown role', () => {
      const loading = new RecordingCtx()
      drawMap(
        loading,
        viewport,
        near,
        scene({ markers, icons: { get: () => null, tinted: () => null } }),
      )
      expect(loading.images).toHaveLength(0)
      expect(loading.arcs).toHaveLength(1)
      const unknown = new RecordingCtx()
      drawMap(unknown, viewport, near, scene({ markers: [marker({ role: 'Bard' })], icons }))
      expect(unknown.images).toHaveLength(0)
    })

    it('rings the selected player and writes who they are', () => {
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, near, scene({ markers, selected: '1' }))
      expect(ctx.arcs).toHaveLength(2)
      expect(ctx.texts.slice(-2)).toEqual(['Anna', 'Medic · BAKER'])
    })

    it('writes the role of the selected player in the language of the interface', () => {
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, near, scene({ markers, selected: '1', language: 'ru' }))
      expect(ctx.texts).toContain('Медик · BAKER')
    })

    it('shows nothing extra when the selected player is not in the frame', () => {
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, near, scene({ markers, selected: 'gone' }))
      expect(ctx.arcs).toHaveLength(1)
      expect(ctx.texts).not.toContain('Medic · BAKER')
    })

    it('writes the names over the markers when zoomed in', () => {
      const close = new RecordingCtx()
      drawMap(close, viewport, near, scene({ markers }))
      expect(close.texts).toContain('Anna')
      const wide = new RecordingCtx()
      drawMap(wide, viewport, far, scene({ markers }))
      expect(wide.texts).toEqual([])
    })
  })

  describe('deaths', () => {
    const TRACE = '#ffc832'
    const AXIS = '#ff6a5c'
    const from = { x: -5000, y: 0 }
    const strokesAt = (age: number, over: Partial<Scene> = {}) => {
      const ctx = new RecordingCtx()
      const deaths = [{ x: 0, y: 0, side: 'axis' as const, from, age }]
      drawMap(ctx, viewport, centeredCamera(viewport), scene({ deaths, ...over }))
      const alphaOf = (color: string) => ctx.strokes.find((s) => s.color === color)?.alpha
      return { trace: alphaOf(TRACE), cross: alphaOf(AXIS) }
    }

    it('draws a line from the killer and a cross in the colour of the victim', () => {
      expect(strokesAt(0)).toEqual({ trace: 1, cross: 1 })
    })

    it('fades the line first and the cross after it', () => {
      expect(strokesAt(300)).toEqual({ trace: 0.5, cross: 0.8 })
      expect(strokesAt(750)).toEqual({ trace: undefined, cross: 0.5 })
    })

    it('draws only the cross when the killer is not on the map', () => {
      const deaths = [{ x: 0, y: 0, side: 'axis' as const, from: null, age: 0 }]
      expect(strokesAt(0, { deaths })).toEqual({ trace: undefined, cross: 1 })
    })

    it('hides them together with the players', () => {
      const visible = { ...ALL_VISIBLE, players: false }
      expect(strokesAt(0, { visible })).toEqual({ trace: undefined, cross: undefined })
    })
  })

  describe('spawn points and vehicles', () => {
    const image = {} as CanvasImageSource
    const icons = { get: () => image, tinted: () => image }
    const spawn = (kind: 'garrison' | 'outpost', x: number) => ({
      x,
      y: 0,
      side: 'allies' as const,
      kind,
      lastSeen: 0,
      count: 1,
    })
    const crew = {
      side: 'axis' as const,
      unit: 'ABLE',
      x: 5000,
      y: 5000,
      kind: 'armor' as const,
      crew: ['1', '2'],
    }
    const things = scene({
      spawns: [spawn('garrison', 0), spawn('outpost', 10_000)],
      vehicles: [crew],
      icons,
    })

    it('draws an icon with an outline for each garrison and outpost, and a badge for a vehicle', () => {
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, centeredCamera(viewport), things)
      expect(ctx.rects.filter((r) => r.w === 18)).toHaveLength(1)
      expect(ctx.images).toHaveLength(5)
    })

    it('paints each spawn in the colour of its side, on a dark outline', () => {
      const painted: string[] = []
      const tinted = (icon: string, color: string) => {
        painted.push(`${icon} ${color}`)
        return image
      }
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, centeredCamera(viewport), {
        ...things,
        spawns: [spawn('garrison', 0)],
        vehicles: [],
        icons: { get: () => image, tinted },
      })
      expect(painted).toEqual(['garrison #0b1220', 'garrison #4da3ff'])
    })

    it('hides each kind on its own', () => {
      const count = (over: Partial<Scene['visible']>) => {
        const ctx = new RecordingCtx()
        const visible = { ...things.visible, ...over }
        drawMap(ctx, viewport, centeredCamera(viewport), { ...things, visible })
        return ctx.images.length
      }
      expect(count({ garrisons: false })).toBe(3)
      expect(count({ outposts: false })).toBe(3)
      expect(count({ vehicles: false })).toBe(4)
      expect(count({ garrisons: false, outposts: false, vehicles: false })).toBe(0)
    })

    it('hides the capture points and the players', () => {
      const layer = layersOf('warfare')[0]
      const withLayer = scene({ layer, markers: [marker()] })
      const all = new RecordingCtx()
      drawMap(all, viewport, centeredCamera(viewport), withLayer)
      const none = new RecordingCtx()
      const visible = { ...withLayer.visible, points: false, players: false }
      drawMap(none, viewport, centeredCamera(viewport), { ...withLayer, visible })
      expect(all.arcs).toHaveLength(objectivesOf(layer).length + 1)
      expect(none.arcs).toHaveLength(0)
    })

    it('tints the rows a side holds and nothing else', () => {
      const territory = {
        owners: ['allies', 'allies', 'none', 'axis', 'axis'] as const,
        contested: [2],
      }
      const tinted = (over: Partial<Scene>) => {
        const ctx = new RecordingCtx()
        drawMap(ctx, viewport, centeredCamera(viewport), scene({ territory, ...over }))
        return ctx.rects.filter((r) => r.color === '#4da3ff' || r.color === '#ff6a5c')
      }
      expect(tinted({}).map((r) => r.color)).toEqual(['#4da3ff', '#4da3ff', '#ff6a5c', '#ff6a5c'])
      expect(tinted({ visible: { ...ALL_VISIBLE, territory: false } })).toHaveLength(0)
      expect(tinted({ territory: null })).toHaveLength(0)
    })

    it('draws only the vehicle badge, and no spawns, while the icons load', () => {
      const ctx = new RecordingCtx()
      drawMap(ctx, viewport, centeredCamera(viewport), { ...things, icons: null })
      expect(ctx.rects.filter((r) => r.w === 18)).toHaveLength(1)
      expect(ctx.images).toHaveLength(0)
    })
  })
})
