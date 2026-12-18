import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { I18nextProvider } from 'react-i18next'
import { layersOf, objectivesOf } from '../catalog'
import i18n from '../i18n'
import { MapView } from './MapView'
import { EMPTY_SCENE, type Scene } from './scene'
import { RecordingCtx, canvases, marker } from './testing'

const layer = layersOf('skirmish')[0]
const scene: Scene = { ...EMPTY_SCENE, layer }

beforeEach(async () => {
  await i18n.changeLanguage('en')
  Object.defineProperty(HTMLCanvasElement.prototype, 'clientWidth', {
    configurable: true,
    value: 1000,
  })
  Object.defineProperty(HTMLCanvasElement.prototype, 'clientHeight', {
    configurable: true,
    value: 1000,
  })
  vi.spyOn(globalThis, 'requestAnimationFrame').mockImplementation((callback) => {
    queueMicrotask(() => callback(0))
    return 1
  })
})

afterEach(() => vi.restoreAllMocks())

async function show(onFrame?: (ms: number) => void): Promise<RecordingCtx> {
  const view = render(
    <I18nextProvider i18n={i18n}>
      <MapView scene={scene} onFrame={onFrame} />
    </I18nextProvider>,
  )
  await act(async () => {})
  return canvases.get(view.container.querySelector('canvas')!)!
}

const radius = (ctx: RecordingCtx) => ctx.arcs[ctx.arcs.length - 1].r

describe('MapView', () => {
  it('draws the points of the layer once it is on screen', async () => {
    const frames: number[] = []
    const ctx = await show((ms) => frames.push(ms))
    expect(ctx.arcs).toHaveLength(objectivesOf(layer).length)
    expect(frames).toHaveLength(1)
  })

  it('zooms in and out with the buttons', async () => {
    const ctx = await show()
    const before = radius(ctx)
    await userEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
    await act(async () => {})
    expect(radius(ctx)).toBeCloseTo(before * 1.5)
    await userEvent.click(screen.getByRole('button', { name: 'Zoom out' }))
    await act(async () => {})
    expect(radius(ctx)).toBeCloseTo(before)
  })

  it('zooms with the wheel', async () => {
    const ctx = await show()
    const before = radius(ctx)
    fireEvent.wheel(document.querySelector('canvas')!, { deltaY: -200, clientX: 500, clientY: 500 })
    await act(async () => {})
    expect(radius(ctx)).toBeGreaterThan(before)
  })

  it('pans by dragging and comes back with the centre button', async () => {
    const ctx = await show()
    const canvas = document.querySelector('canvas')!
    canvas.setPointerCapture = () => undefined
    const [first] = objectivesOf(layer)
    const x = () => ctx.arcs.at(-objectivesOf(layer).length)!.x
    const start = x()
    await userEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
    await act(async () => {})
    const zoomed = x()
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 400, clientY: 400 })
    fireEvent.pointerMove(canvas, { pointerId: 1, clientX: 450, clientY: 400 })
    fireEvent.pointerUp(canvas, { pointerId: 1 })
    await act(async () => {})
    expect(x()).toBeCloseTo(zoomed + 50)
    await userEvent.click(screen.getByRole('button', { name: 'Centre the map' }))
    await act(async () => {})
    expect(x()).toBeCloseTo(start)
    expect(first).toBeDefined()
  })

  it('does not draw while the tab is hidden', async () => {
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
    const frames: number[] = []
    await show((ms) => frames.push(ms))
    expect(frames).toEqual([])
    hidden.mockReturnValue(false)
    document.dispatchEvent(new Event('visibilitychange'))
    await act(async () => {})
    expect(frames).toHaveLength(1)
  })

  it('names the buttons in Russian too', async () => {
    await i18n.changeLanguage('ru')
    await show()
    expect(screen.getByRole('button', { name: 'Центрировать карту' })).toBeInTheDocument()
  })

  describe('clicking a player', () => {
    const players: Scene = { ...scene, markers: [marker({ id: 'p1', x: 30_000, y: 10_000 })] }

    async function showPlayers(onSelect: (id: string | null) => void) {
      const view = render(
        <I18nextProvider i18n={i18n}>
          <MapView scene={players} onSelect={onSelect} />
        </I18nextProvider>,
      )
      await act(async () => {})
      return {
        canvas: view.container.querySelector('canvas')!,
        ctx: canvases.get(view.container.querySelector('canvas')!)!,
      }
    }

    // 1000 px for 200000 cm: a player at (30000, 10000) is at (650, 550) on the fitted map
    const click = (canvas: HTMLCanvasElement, x: number, y: number) => {
      fireEvent.pointerDown(canvas, { clientX: x, clientY: y, pointerId: 1 })
      fireEvent.pointerUp(canvas, { clientX: x, clientY: y, pointerId: 1 })
    }

    it('selects the player and centres the camera on them', async () => {
      const picked: (string | null)[] = []
      const { canvas, ctx } = await showPlayers((id) => picked.push(id))
      click(canvas, 652, 548)
      await act(async () => {})
      expect(picked).toEqual(['p1'])
      const last = ctx.arcs[ctx.arcs.length - 1]
      expect(last.x).toBeCloseTo(500, 0)
      expect(last.y).toBeCloseTo(500, 0)
    })

    it('selects nobody when the click is on an empty place', async () => {
      const picked: (string | null)[] = []
      const { canvas } = await showPlayers((id) => picked.push(id))
      click(canvas, 100, 100)
      expect(picked).toEqual([null])
    })

    it('does not select anyone while dragging the map', async () => {
      const picked: (string | null)[] = []
      const { canvas } = await showPlayers((id) => picked.push(id))
      fireEvent.pointerDown(canvas, { clientX: 652, clientY: 548, pointerId: 1 })
      fireEvent.pointerMove(canvas, { clientX: 700, clientY: 548, pointerId: 1 })
      fireEvent.pointerUp(canvas, { clientX: 700, clientY: 548, pointerId: 1 })
      expect(picked).toEqual([])
    })
  })
})
