import { act, render, screen } from '@testing-library/react'
import { I18nextProvider } from 'react-i18next'
import i18n from '../i18n'
import { KillOverlay } from './KillOverlay'
import { killOptions, overlayKind } from './options'

class FakeSocket {
  static opened: FakeSocket[] = []
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  constructor() {
    FakeSocket.opened.push(this)
  }
  close() {}
  send(message: object) {
    act(() => this.onmessage?.({ data: JSON.stringify(message) }))
  }
}

const open = () => new FakeSocket() as unknown as WebSocket
const URL_ = new URL('ws://127.0.0.1:7790/stream')
const kill = (t: number, by: string, to: string, weapon = 'M1 GARAND') => ({
  type: 'kill',
  t,
  by: { id: by, name: by, side: 'allies' },
  to: { id: to, name: to, side: 'axis' },
  weapon,
  team_kill: false,
})

function show(search = '') {
  const view = render(
    <I18nextProvider i18n={i18n}>
      <KillOverlay url={URL_} options={killOptions(search)} open={open} />
    </I18nextProvider>,
  )
  const socket = FakeSocket.opened.at(-1)!
  socket.send({ type: 'hello', protocol: 1, source: 'live' })
  const at = (t: number, events: object[], type = 'update') =>
    socket.send({ type, frame: { t, session: {}, players: [] }, events })
  return { ...view, at }
}

const rows = () => screen.queryAllByRole('listitem').map((row) => row.textContent)

beforeEach(async () => {
  FakeSocket.opened = []
  await i18n.changeLanguage('en')
})
afterEach(() => vi.useRealTimers())

describe('killOptions', () => {
  it('has usual values for everything', () => {
    expect(killOptions('')).toMatchObject({ lines: 6, seconds: 10, align: 'right', lang: null })
  })

  it('reads the link', () => {
    const search = '?lines=3&seconds=0&size=32&align=left&weapon=both&plate=0&allies=00ff00&lang=ru'
    expect(killOptions(search)).toEqual({
      lines: 3,
      seconds: 0,
      size: 32,
      align: 'left',
      weapon: 'both',
      plate: 0,
      allies: '#00ff00',
      axis: '#ff6a5c',
      lang: 'ru',
    })
  })

  it('keeps nonsense out', () => {
    expect(killOptions('?lines=-5&size=9999&seconds=x&align=up&axis=red')).toMatchObject({
      lines: 1,
      size: 100,
      seconds: 10,
      align: 'right',
      axis: '#ff6a5c',
    })
  })

  it('knows its own kind only', () => {
    expect(overlayKind('?overlay=kills&live')).toBe('kills')
    expect(overlayKind('?live')).toBeNull()
  })
})

describe('KillOverlay', () => {
  it('shows the latest kills and lets each go after its time', () => {
    const { at } = show('?lines=2&seconds=5&weapon=name')
    at(10_000, [kill(1000, 'Old', 'Gone'), kill(8000, 'Anna', 'Boris')], 'snapshot')
    expect(rows()).toEqual(['AnnaM1 GarandBoris'])
    at(11_000, [kill(10_500, 'Carl', 'Dora'), kill(10_600, 'Emil', 'Fred')])
    expect(rows()).toEqual(['CarlM1 GarandDora', 'EmilM1 GarandFred'])
    at(16_000, [])
    expect(rows()).toEqual([])
  })

  it('draws the weapon and colours the names as the link says', () => {
    const { at } = show('?allies=00ff00')
    at(1000, [kill(500, 'Anna', 'Boris')], 'snapshot')
    expect(screen.getByRole('img', { name: 'M1 Garand' })).toBeInTheDocument()
    expect(screen.getByText('Anna')).toHaveStyle({ color: '#00ff00' })
    expect(document.body.style.backgroundColor).toBe('transparent')
  })

  it('connects again by itself', () => {
    vi.useFakeTimers()
    show()
    act(() => FakeSocket.opened[0].onclose?.())
    expect(FakeSocket.opened).toHaveLength(1)
    act(() => vi.advanceTimersByTime(3000))
    expect(FakeSocket.opened).toHaveLength(2)
  })
})
