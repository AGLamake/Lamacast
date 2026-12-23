import { act, fireEvent, render, screen } from '@testing-library/react'
import { I18nextProvider } from 'react-i18next'
import i18n from '../i18n'
import { streamUrl } from '../live/stream'
import { KillOverlay } from './KillOverlay'
import { MapOverlay } from './MapOverlay'
import { OverlaySetup } from './OverlaySetup'
import { overlayLink, parseStream } from './link'
import { killOptions, killQuery, mapOptions, mapQuery } from './options'
import { sampleSocket } from './sample'

class FakeSocket {
  static opened: FakeSocket[] = []
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  constructor(readonly url: URL) {
    FakeSocket.opened.push(this)
  }
  close() {}
  send(message: object) {
    act(() => this.onmessage?.({ data: JSON.stringify(message) }))
  }
}

const open = (url: URL) => new FakeSocket(url) as unknown as WebSocket
const APP = { host: '127.0.0.1:7790', secure: false, token: 'secret' }

const wrapped = (node: React.ReactNode) => <I18nextProvider i18n={i18n}>{node}</I18nextProvider>

beforeEach(async () => {
  FakeSocket.opened = []
  await i18n.changeLanguage('en')
})
afterEach(() => vi.useRealTimers())

describe('the query of an overlay', () => {
  it('tells only what differs from the usual', () => {
    expect(killQuery(killOptions('')).toString()).toBe('')
    expect(mapQuery(mapOptions('')).toString()).toBe('')
  })

  it('reads back as it was chosen', () => {
    const kills = killOptions('?lines=3&seconds=0&size=32&align=left&allies=00ff00&lang=ru')
    expect(killOptions(`?${killQuery(kills)}`)).toEqual(kills)
    const map = mapOptions('?hide=garrisons,points&opacity=50&axis=123456&lang=en')
    expect(mapOptions(`?${mapQuery(map)}`)).toEqual(map)
  })
})

describe('overlayLink', () => {
  const page = 'http://127.0.0.1:7790/'

  it('keeps the token of a stream in the fragment', () => {
    const stream = parseStream(' ws://127.0.0.1:7791/stream?token=a%2Bb ')!
    const link = new URL(overlayLink(page, 'kills', new URLSearchParams('lines=3'), stream))
    expect(link.search).not.toContain('token')
    expect(streamUrl(link)!.href).toBe('ws://127.0.0.1:7791/stream?token=a%2Bb')
    expect(killOptions(link.search).lines).toBe(3)
  })

  it('follows the server of the page', () => {
    const link = overlayLink(page, 'map', new URLSearchParams(), { address: null, token: 't' })
    expect(link).toBe('http://127.0.0.1:7790/?overlay=map&live#token=t')
  })

  it('takes WebSocket addresses only', () => {
    expect(parseStream('http://127.0.0.1/stream')).toBeNull()
    expect(parseStream('nonsense')).toBeNull()
  })
})

describe('sample match', () => {
  async function ready() {
    await act(() => new Promise((done) => setTimeout(done, 10)))
  }
  const url = new URL('ws://sample.invalid')

  it('fills the longest kill feed', async () => {
    render(
      wrapped(<KillOverlay url={url} options={killOptions('?lines=30')} open={sampleSocket} />),
    )
    await ready()
    expect(screen.getAllByRole('listitem')).toHaveLength(30)
  })

  it('draws the minimap', async () => {
    const { container } = render(
      wrapped(<MapOverlay url={url} options={mapOptions('')} open={sampleSocket} />),
    )
    await ready()
    expect(container.querySelector('canvas')).toBeInTheDocument()
  })
})

const preview = () => screen.getByTitle('Preview').getAttribute('src')!
const linkShown = () => screen.queryByRole<HTMLInputElement>('textbox', { name: 'Link for OBS' })
const minimap = () => fireEvent.click(screen.getByRole('button', { name: 'Minimap' }))

function follow(address: string) {
  const field = screen.getByLabelText('Stream')
  fireEvent.change(field, { target: { value: address } })
  fireEvent.blur(field)
}

describe('OverlaySetup', () => {
  const show = (app: typeof APP | null = APP) =>
    render(wrapped(<OverlaySetup app={app} open={open} />))

  it('copies the link the preview is made from, without showing the token', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
    show()
    fireEvent.change(screen.getByLabelText('Lines'), { target: { value: '3' } })
    expect(linkShown()!.value).not.toContain('secret')
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Copy' })))
    const link = writeText.mock.calls[0][0] as string
    expect(link).toContain('?overlay=kills&live&lines=3&lang=en#token=secret')
    expect(preview()).toContain('?overlay=kills&sample&lines=3&lang=en')
    fireEvent.click(screen.getByRole('checkbox', { name: /stream itself/ }))
    expect(preview()).toBe(link)
    vi.unstubAllGlobals()
  })

  it('gives no minimap link for the stream of the app', () => {
    show()
    minimap()
    expect(screen.getByRole('alert')).toHaveTextContent('--team-of')
    expect(linkShown()).not.toBeInTheDocument()
  })

  it('gives a minimap link for a stream cut by its server, and none for a full one', () => {
    show()
    minimap()
    follow('ws://127.0.0.1:7791/stream')
    expect(linkShown()!.value).toContain('stream=ws%3A%2F%2F127.0.0.1%3A7791%2Fstream')
    const socket = FakeSocket.opened.at(-1)!
    socket.send({ type: 'hello', protocol: 1, source: 'live', view: 'team' })
    expect(screen.getByText(/one team/)).toBeInTheDocument()
    socket.send({ type: 'hello', protocol: 1, source: 'live', view: 'admin' })
    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(linkShown()).not.toBeInTheDocument()
  })

  it('asks for a stream where there is no app', () => {
    show(null)
    expect(screen.getByText(/lamacast serve prints/)).toBeInTheDocument()
    follow('somewhere')
    expect(screen.getByText(/ws:\/\/ or wss/)).toBeInTheDocument()
    expect(FakeSocket.opened).toHaveLength(0)
  })
})
