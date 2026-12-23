import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { I18nextProvider } from 'react-i18next'
import { App } from '../App'
import i18n from '../i18n'

const FIXTURES = resolve(dirname(fileURLToPath(import.meta.url)), '../../../tests/fixtures/lcast')
const bytes = (name: string) => new Uint8Array(readFileSync(resolve(FIXTURES, name)))

function renderApp() {
  return render(
    <I18nextProvider i18n={i18n}>
      <App />
    </I18nextProvider>,
  )
}

function choose(name: string, content: Uint8Array = bytes(name)) {
  const input = screen.getByTestId('recording-input')
  return userEvent.upload(input, new File([content as BlobPart], name))
}

beforeEach(async () => {
  localStorage.clear()
  history.replaceState(null, '', '/')
  await i18n.changeLanguage('en')
  Object.defineProperty(HTMLCanvasElement.prototype, 'clientWidth', {
    configurable: true,
    value: 800,
  })
  Object.defineProperty(HTMLCanvasElement.prototype, 'clientHeight', {
    configurable: true,
    value: 600,
  })
})

afterEach(() => vi.restoreAllMocks())

describe('file mode', () => {
  it('opens a recording from the disk and shows the match', async () => {
    renderApp()
    await choose('warfare.lcast')
    expect(await screen.findByText('warfare.lcast')).toBeInTheDocument()
    expect(screen.getByText(/Test server/)).toBeInTheDocument()
    const slider = await screen.findByRole('slider', { name: 'Time in the match' })
    await waitFor(() => expect(slider).toHaveAttribute('max', '61000'))
  })

  it('makes no network request while opening a file', async () => {
    const fetched = vi.spyOn(globalThis, 'fetch')
    const sockets = vi.spyOn(globalThis, 'WebSocket')
    const xhr = vi.spyOn(XMLHttpRequest.prototype, 'open')
    const beacon = vi.fn()
    Object.defineProperty(navigator, 'sendBeacon', { configurable: true, value: beacon })
    renderApp()
    await choose('warfare.lcast')
    await screen.findByRole('slider', { name: 'Time in the match' })
    await act(async () => {})
    expect(fetched).not.toHaveBeenCalled()
    expect(sockets).not.toHaveBeenCalled()
    expect(xhr).not.toHaveBeenCalled()
    expect(beacon).not.toHaveBeenCalled()
  })

  it('says so when the file is not a recording', async () => {
    renderApp()
    await choose('x.lcast', new TextEncoder().encode('not a recording'))
    expect(await screen.findByRole('alert')).toHaveTextContent('not a Lamacast recording')
  })

  it('asks to update for a newer recording', async () => {
    renderApp()
    await choose('newer.lcast')
    expect(await screen.findByRole('alert')).toHaveTextContent('please update')
  })

  it('goes back to the start page with Close', async () => {
    renderApp()
    await choose('conquest.lcast')
    await userEvent.click(await screen.findByRole('button', { name: 'Close' }))
    expect(
      screen.getByText('The file is read in your browser and is not uploaded anywhere.'),
    ).toBeInTheDocument()
  })

  it('opens a recording given as ?url=', async () => {
    history.replaceState(null, '', '/?url=https%3A%2F%2Fa.example%2Fmatch.lcast')
    const fetched = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(() => Promise.resolve(new Response(bytes('warfare.lcast') as BlobPart)))
    renderApp()
    expect(await screen.findByText('match.lcast')).toBeInTheDocument()
    expect(fetched).toHaveBeenCalledTimes(1)
    expect(String(fetched.mock.calls[0][0])).toBe('https://a.example/match.lcast')
  })

  it('reports an address it will not open, without fetching', async () => {
    history.replaceState(null, '', '/?url=javascript%3Aalert(1)')
    const fetched = vi.spyOn(globalThis, 'fetch')
    renderApp()
    expect(await screen.findByRole('alert')).toHaveTextContent('cannot be opened')
    expect(fetched).not.toHaveBeenCalled()
  })

  it('reports a failed download', async () => {
    history.replaceState(null, '', '/?url=https%3A%2F%2Fa.example%2Fgone.lcast')
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('no', { status: 404 }))
    renderApp()
    expect(await screen.findByRole('alert')).toHaveTextContent('did not give the recording')
  })
})

describe('layers', () => {
  it('has a switch for everything the map shows, all on at first', async () => {
    renderApp()
    await choose('field.lcast')
    for (const name of ['Capture points', 'Players', 'Garrisons', 'Outposts', 'Vehicles']) {
      expect(await screen.findByRole('checkbox', { name })).toBeChecked()
    }
  })

  it('hides a layer with its switch and shows it again', async () => {
    renderApp()
    await choose('field.lcast')
    const garrisons = await screen.findByRole('checkbox', { name: 'Garrisons' })
    await userEvent.click(garrisons)
    expect(garrisons).not.toBeChecked()
    await userEvent.click(garrisons)
    expect(garrisons).toBeChecked()
  })

  it('remembers the layers and the colours, and forgets them on request', async () => {
    const first = renderApp()
    await choose('field.lcast')
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Vehicles' }))
    fireEvent.change(screen.getByLabelText('Allies'), { target: { value: '#00ff00' } })
    first.unmount()

    renderApp()
    await choose('field.lcast')
    expect(await screen.findByRole('checkbox', { name: 'Vehicles' })).not.toBeChecked()
    expect(screen.getByLabelText('Allies')).toHaveValue('#00ff00')
    const css = () => document.documentElement.style.getPropertyValue('--color-allies')
    expect(css()).toBe('#00ff00')

    await userEvent.click(screen.getByText('Colours'))
    await userEvent.click(screen.getByRole('button', { name: 'Reset the settings' }))
    expect(screen.getByRole('checkbox', { name: 'Vehicles' })).toBeChecked()
    expect(css()).toBe('#4da3ff')
  })
})

describe('kill feed and chat', () => {
  it('shows the kills and the chat of the recording up to the chosen moment', async () => {
    renderApp()
    await choose('warfare.lcast')
    const kills = await screen.findByRole('region', { name: 'Kills' })
    const chat = await screen.findByRole('region', { name: 'Chat' })
    const slider = await screen.findByRole('slider', { name: 'Time in the match' })
    await waitFor(() => expect(slider).toHaveAttribute('max', '61000'))
    expect(within(kills).getByText('No kills yet')).toBeInTheDocument()

    fireEvent.change(slider, { target: { value: '5000' } })
    expect(await within(kills).findByText('M1 Garand')).toBeInTheDocument()
    expect(within(kills).getAllByRole('listitem')).toHaveLength(1)
    expect(within(chat).getByText('No messages')).toBeInTheDocument()

    fireEvent.change(slider, { target: { value: '61000' } })
    expect(await within(kills).findByText('Karabiner 98k')).toBeInTheDocument()
    expect(within(kills).getAllByRole('listitem')).toHaveLength(2)
    expect(within(chat).getAllByRole('listitem')).toHaveLength(2)
    expect(within(chat).getByText(/привет <script>/)).toBeInTheDocument()
  })
})

describe('match bar', () => {
  it('follows the score as the recording goes on', async () => {
    renderApp()
    await choose('warfare.lcast')
    const bar = await screen.findByRole('region', { name: 'Match' })
    expect(bar).toHaveTextContent('0 – 2')
    const slider = await screen.findByRole('slider', { name: 'Time in the match' })
    await waitFor(() => expect(slider).toHaveAttribute('max', '61000'))
    fireEvent.change(slider, { target: { value: '61000' } })
    await waitFor(() => expect(bar).toHaveTextContent('2 – 2'))
  })

  it('shows morale in Conquest', async () => {
    renderApp()
    await choose('conquest.lcast')
    const bar = await screen.findByRole('region', { name: 'Match' })
    expect(bar).toHaveTextContent('100 – 100')
    expect(bar).toHaveTextContent('morale')
  })
})

describe('scoreboard', () => {
  it('swaps the map for the table of the players and back', async () => {
    renderApp()
    await choose('field.lcast')
    const toggle = await screen.findByRole('button', { name: 'Scoreboard' })
    fireEvent.click(toggle)
    expect(await screen.findByRole('region', { name: 'Allies' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Axis' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Map' }))
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Allies' })).toBeNull())
  })
})

describe('hotkeys', () => {
  it('opens and closes the scoreboard with Tab', async () => {
    renderApp()
    await choose('field.lcast')
    await screen.findByRole('button', { name: 'Scoreboard' })
    await userEvent.keyboard('{Tab}')
    expect(await screen.findByRole('region', { name: 'Allies' })).toBeInTheDocument()
    await userEvent.keyboard('{Tab}')
    expect(screen.queryByRole('region', { name: 'Allies' })).toBeNull()
  })

  it('leaves only the map with H, in any layout, and brings the panels back', async () => {
    renderApp()
    await choose('warfare.lcast')
    await screen.findByRole('region', { name: 'Match' })
    fireEvent.keyDown(document.body, { code: 'KeyH', key: 'р' })
    expect(screen.queryByRole('region', { name: 'Match' })).toBeNull()
    expect(screen.queryByRole('searchbox')).toBeNull()
    expect(screen.queryByRole('slider')).toBeNull()
    expect(document.querySelector('canvas')).toBeInTheDocument()
    fireEvent.keyDown(document.body, { code: 'KeyH', key: 'р' })
    expect(screen.getByRole('region', { name: 'Match' })).toBeInTheDocument()
    expect(screen.getByRole('slider')).toBeInTheDocument()
  })

  it('puts the map on the whole screen with F or the button, and back', async () => {
    let shown: Element | null = null
    const show = (element: Element | null) => {
      shown = element
      document.dispatchEvent(new Event('fullscreenchange'))
      return Promise.resolve()
    }
    const requested = vi.fn(function (this: Element) {
      return show(this)
    })
    Object.defineProperties(document, {
      fullscreenEnabled: { configurable: true, value: true },
      fullscreenElement: { configurable: true, get: () => shown },
      exitFullscreen: { configurable: true, value: () => show(null) },
    })
    Object.defineProperty(Element.prototype, 'requestFullscreen', {
      configurable: true,
      value: requested,
    })
    renderApp()
    await choose('warfare.lcast')
    await screen.findByRole('region', { name: 'Match' })
    const toolbar = screen.getByRole('button', { name: 'Close' }).parentElement
    await userEvent.keyboard('f')
    expect(requested).toHaveBeenCalledTimes(1)
    expect(toolbar).toHaveClass('hidden')
    expect(shown).toContainElement(screen.getByRole('region', { name: 'Match' }))
    expect(shown).toContainElement(screen.getByRole('slider'))
    await userEvent.click(screen.getByRole('button', { name: 'Full screen and back (F)' }))
    expect(shown).toBeNull()
    expect(toolbar).not.toHaveClass('hidden')
    for (const name of ['fullscreenEnabled', 'fullscreenElement', 'exitFullscreen'])
      Reflect.deleteProperty(document, name)
    Reflect.deleteProperty(Element.prototype, 'requestFullscreen')
  })

  it('leaves typing in a field and browser shortcuts alone', async () => {
    renderApp()
    await choose('warfare.lcast')
    const search = await screen.findByRole('searchbox')
    await userEvent.type(search, 'hh')
    expect(search).toHaveValue('hh')
    await userEvent.tab()
    expect(search).not.toHaveFocus()
    expect(screen.queryByRole('region', { name: 'Allies' })).toBeNull()
    fireEvent.keyDown(document.body, { code: 'KeyH', key: 'h', ctrlKey: true })
    expect(screen.getByRole('searchbox')).toBeInTheDocument()
  })
})

describe('replay timeline', () => {
  it('steps 10 seconds back and forward within the recording', async () => {
    renderApp()
    await choose('warfare.lcast')
    const slider = await screen.findByRole('slider', { name: 'Time in the match' })
    await waitFor(() => expect(slider).toHaveAttribute('max', '61000'))
    const back = screen.getByRole('button', { name: 'Back 10 seconds' })
    const forward = screen.getByRole('button', { name: 'Forward 10 seconds' })
    fireEvent.click(forward)
    fireEvent.click(forward)
    expect(slider).toHaveValue('20000')
    fireEvent.click(back)
    expect(slider).toHaveValue('10000')
    fireEvent.click(back)
    fireEvent.click(back)
    expect(slider).toHaveValue('0')
    fireEvent.change(slider, { target: { value: '55000' } })
    fireEvent.click(forward)
    expect(slider).toHaveValue('61000')
    await userEvent.keyboard('{ArrowLeft}')
    expect(slider).toHaveValue('51000')
    await userEvent.keyboard('{ArrowRight}')
    expect(slider).toHaveValue('61000')
  })

  it('has marks for the kills and the score changes, and a click on one goes there', async () => {
    renderApp()
    await choose('warfare.lcast')
    const slider = await screen.findByRole('slider', { name: 'Time in the match' })
    await waitFor(() => expect(slider).toHaveAttribute('max', '61000'))
    const marks = within(await screen.findByRole('group', { name: 'Events on the timeline' }))
    fireEvent.click(await marks.findByRole('button', { name: '0:00:05 · Kills: 1' }))
    expect(slider).toHaveValue('5000')
    fireEvent.click(await marks.findByRole('button', { name: '0:00:25 · Score 1–2' }))
    expect(slider).toHaveValue('25000')
  })

  it('plays on its own at the chosen speed, stops at the end and plays again from the start', async () => {
    renderApp()
    await choose('warfare.lcast')
    const slider = (await screen.findByRole('slider', {
      name: 'Time in the match',
    })) as HTMLInputElement
    await waitFor(() => expect(slider).toHaveAttribute('max', '61000'))

    let now = 0
    let next = 0
    const queued = new Map<number, FrameRequestCallback>()
    vi.spyOn(performance, 'now').mockImplementation(() => now)
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
      queued.set(++next, callback)
      return next
    })
    vi.stubGlobal('cancelAnimationFrame', (id: number) => queued.delete(id))
    const frame = async (ms: number) => {
      now += ms
      const due = [...queued.values()]
      queued.clear()
      await act(async () => due.forEach((callback) => callback(now)))
    }

    fireEvent.change(screen.getByRole('combobox', { name: 'Speed' }), { target: { value: '32' } })
    fireEvent.click(screen.getByRole('button', { name: 'Play' }))
    await frame(0)
    for (let i = 0; i < 4; i++) await frame(250)
    expect(Number(slider.value)).toBeGreaterThanOrEqual(32_000)
    for (let i = 0; i < 6; i++) await frame(250)
    expect(slider.value).toBe('61000')
    expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Play' }))
    await frame(0)
    await frame(100)
    expect(Number(slider.value)).toBeLessThan(10_000)
    vi.unstubAllGlobals()
  })

  it('pauses where it is', async () => {
    renderApp()
    await choose('warfare.lcast')
    const slider = await screen.findByRole('slider', { name: 'Time in the match' })
    await waitFor(() => expect(slider).toHaveAttribute('max', '61000'))
    fireEvent.click(screen.getByRole('button', { name: 'Play' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Pause' }))
    const stopped = (slider as HTMLInputElement).value
    await new Promise((resolve) => setTimeout(resolve, 100))
    expect((slider as HTMLInputElement).value).toBe(stopped)
  })
})

describe('log export', () => {
  it('gives the text log of the recording as a download, with no request', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch')
    const urls: Blob[] = []
    URL.createObjectURL = (blob: Blob | MediaSource) => {
      urls.push(blob as Blob)
      return 'blob:log'
    }
    URL.revokeObjectURL = () => {}
    const clicked: string[] = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      clicked.push(this.download)
    })
    renderApp()
    await choose('warfare.lcast')
    fireEvent.click(await screen.findByRole('button', { name: 'Download log' }))
    await waitFor(() => expect(clicked).toEqual(['warfare.log.txt']))
    const text = await urls[0].text()
    expect(text.split('\n')[0]).toBe('-- Exported from a Lamacast recording')
    expect(text).toMatch(/\tKILL {16}\t.*M1 GARAND/)
    expect(text.endsWith('\n')).toBe(true)
    expect(fetch).not.toHaveBeenCalled()
  })
})
