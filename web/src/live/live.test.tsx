import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { I18nextProvider } from 'react-i18next'
import { App } from '../App'
import i18n from '../i18n'
import type { Frame, PlayerRow } from '../recording'
import type { Json } from '../recording/types'
import { INITIAL, PROTOCOL_VERSION, closed, receive, shownTime, streamUrl } from './stream'

function player(id: string, name: string, side: string, x: number): PlayerRow {
  return {
    id,
    name,
    side,
    faction: '',
    clantag: '',
    unit: 'ABLE',
    role: 'rifleman',
    loadout: '',
    level: 10,
    kills: 0,
    deaths: 0,
    team_kills: 0,
    vehicles_destroyed: 0,
    combat_score: 0,
    offense_score: 0,
    defense_score: 0,
    support_score: 0,
    pos: [x, 0, 0],
  }
}

function frame(t: number, x = 0): Frame {
  return {
    t,
    session: {
      server: 'Live server',
      map: 'foy_warfare',
      mode: 'warfare',
      allied_faction: 'us',
      axis_faction: 'ger',
      allied_score: 2,
      axis_score: 3,
      morale: null,
      match_time: t,
      remaining_time: 0,
      allied_players: 1,
      axis_players: 1,
      max_players: 100,
      queue: 0,
      max_queue: 6,
    },
    players: [player('1', 'Yato', 'allies', x), player('2', 'Neon', 'axis', 5000)],
  }
}

const kill = (t: number) => ({
  type: 'kill',
  t,
  at: null,
  by: { id: '1', name: 'Yato', side: 'allies' },
  to: { id: '2', name: 'Neon', side: 'axis' },
  weapon: 'M1 GARAND',
  team_kill: false,
})

const hello = { type: 'hello', protocol: PROTOCOL_VERSION, app: '0.1.0', source: 'live' }
const state = (t: number, events: Json[] = [], spawns: Json[] = []) => ({
  frame: frame(t),
  events,
  spawns,
  vehicles: [],
  allies: {},
  axis: {},
})

function play(...messages: Json[]) {
  return messages.reduce(
    (current, message, index) => receive(current, message, index * 1000),
    INITIAL,
  )
}

describe('stream state', () => {
  it('starts streaming once the server says hello in a known protocol', () => {
    expect(play(hello)).toMatchObject({ status: 'streaming', source: 'live' })
    expect(play({ ...hello, source: 'replay' }).source).toBe('replay')
    expect(play({ ...hello, protocol: PROTOCOL_VERSION + 1 }).status).toBe('version')
  })

  it('starts over from a snapshot and adds the events of each update', () => {
    const after = play(
      hello,
      { type: 'update', ...state(1000, [kill(900)]) },
      { type: 'snapshot', ...state(5000, [kill(4000), kill(4500)]) },
      { type: 'update', ...state(6000, [kill(5500)]) },
    )
    expect(after.before?.t).toBe(5000)
    expect(after.latest?.t).toBe(6000)
    expect(after.events.map((event) => event.t)).toEqual([4000, 4500, 5500])
  })

  it('places the deaths of an update, but not the history of a snapshot', () => {
    const after = play(
      hello,
      { type: 'snapshot', ...state(5000, [kill(4500)]) },
      { type: 'update', ...state(6000, [kill(5500)]) },
    )
    expect(after.deaths).toEqual([{ t: 5500, side: 'axis', x: 5000, y: 0, from: { x: 0, y: 0 } }])
  })

  it('takes the spawn points the server found', () => {
    const spawn = { x: 10, y: 20, side: 'axis', kind: 'garrison', last_seen: 900, count: 4 }
    const after = play(hello, {
      type: 'update',
      ...state(1000, [], [spawn, { ...spawn, side: 'none' }]),
    })
    expect(after.spawns).toEqual([
      { x: 10, y: 20, side: 'axis', kind: 'garrison', lastSeen: 900, count: 4 },
    ])
  })

  it('takes the active points the server found, if it sends them', () => {
    const active_points = [null, null, 'P1', null, null]
    const after = play(hello, { type: 'update', ...state(1000), active_points })
    expect(after.activePoints).toEqual(active_points)
    expect(play(hello, { type: 'update', ...state(1000) }).activePoints[2]).toBeNull()
  })

  it('tells an ended stream from a lost one', () => {
    const ended = play(hello, { type: 'end', reason: 'match' })
    expect(ended).toMatchObject({ status: 'ended', reason: 'match' })
    expect(closed(ended).status).toBe('ended')
    expect(closed(play(hello)).status).toBe('lost')
  })

  it('skips messages it does not know', () => {
    const before = play(hello)
    expect(receive(before, { type: 'heartbeat' }, 0)).toBe(before)
  })

  it('shows the moment between the last two frames, paced by how fast they came', () => {
    const live = { ...INITIAL, before: frame(1000), latest: frame(2000), arrived: 10_000, gap: 0 }
    expect(shownTime(live, 10_000)).toBe(1000)
    expect(shownTime(live, 10_500)).toBe(1500)
    expect(shownTime(live, 20_000)).toBe(2000)
    const fast = { ...live, gap: 250 }
    expect(shownTime(fast, 10_125)).toBe(1500)
  })
})

describe('stream address', () => {
  const at = (href: string) => {
    const url = new URL(href)
    return { href, search: url.search, hash: url.hash, host: url.host, protocol: url.protocol }
  }

  it('is the server of the page with ?live', () => {
    expect(streamUrl(at('http://127.0.0.1:7790/?live'))?.href).toBe('ws://127.0.0.1:7790/stream')
    expect(streamUrl(at('https://lamacast.example/?live'))?.href).toBe(
      'wss://lamacast.example/stream',
    )
  })

  it('is the address in ?stream, with the token from the fragment', () => {
    const url = streamUrl(at('http://localhost:5173/?stream=ws://127.0.0.1:7790/stream#token=abc'))
    expect(url?.href).toBe('ws://127.0.0.1:7790/stream?token=abc')
  })

  it('takes only WebSocket addresses', () => {
    expect(streamUrl(at('http://localhost/?stream=https://example.com/x'))).toBeNull()
    expect(streamUrl(at('http://localhost/'))).toBeNull()
  })
})

class FakeSocket {
  static opened: FakeSocket[] = []
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  closedByPage = false

  readonly url: string

  constructor(url: URL | string) {
    this.url = String(url)
    FakeSocket.opened.push(this)
  }

  send(message: Json) {
    act(() => this.onmessage?.({ data: JSON.stringify(message) }))
  }

  drop() {
    act(() => this.onclose?.())
  }

  close() {
    this.closedByPage = true
  }
}

const latestSocket = () => FakeSocket.opened[FakeSocket.opened.length - 1]

function renderApp(address: string) {
  history.replaceState(null, '', address)
  return render(
    <I18nextProvider i18n={i18n}>
      <App />
    </I18nextProvider>,
  )
}

describe('live mode', () => {
  beforeEach(async () => {
    FakeSocket.opened = []
    vi.stubGlobal('WebSocket', FakeSocket)
    await i18n.changeLanguage('en')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    history.replaceState(null, '', '/')
  })

  it('connects to the server of the page and drops the token from the address bar', () => {
    renderApp('/?live#token=s3cret')
    expect(latestSocket().url).toBe(`ws://${location.host}/stream?token=s3cret`)
    expect(location.hash).toBe('')
    expect(screen.getByText('Connecting…')).toBeInTheDocument()
  })

  it('shows the match as a recording is shown: map, kills and scoreboard', async () => {
    renderApp('/?live')
    const socket = latestSocket()
    socket.send(hello)
    socket.send({ type: 'snapshot', ...state(1000, [kill(800)]) })
    expect(screen.getByText('LIVE')).toBeInTheDocument()
    expect(screen.getByText(/Live server/)).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Match' })).toHaveTextContent('us2 – 3ger')
    const feed = screen.getByRole('region', { name: 'Kills' })
    expect(within(feed).getByText('Yato')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Scoreboard' }))
    expect(screen.getByRole('region', { name: 'Allies' })).toBeInTheDocument()
  })

  it('finds a player by name and shows their card', async () => {
    renderApp('/?live')
    const first = frame(1000)
    Object.assign(first.players[1], { level: 87, kills: 9, deaths: 4, combat_score: 321 })
    latestSocket().send(hello)
    latestSocket().send({ type: 'snapshot', ...state(1000), frame: first })
    const search = screen.getByRole('searchbox', { name: 'Find a player' })
    await userEvent.type(search, 'nobody')
    expect(screen.getByText('No such player')).toBeInTheDocument()
    await userEvent.clear(search)
    await userEvent.type(search, 'neo')
    await userEvent.click(screen.getByRole('button', { name: /Neon/ }))

    const card = screen.getByRole('region', { name: 'Selected player' })
    expect(card).toHaveTextContent('Level 87')
    expect(card).toHaveTextContent('2.25')
    expect(card).toHaveTextContent('321')
    expect(search).toHaveValue('')
    await userEvent.click(within(card).getByRole('button', { name: 'Deselect' }))
    expect(screen.queryByRole('region', { name: 'Selected player' })).toBeNull()
  })

  it('says when the stream has ended', () => {
    renderApp('/?live')
    latestSocket().send(hello)
    latestSocket().send({ type: 'end', reason: 'match' })
    latestSocket().drop()
    expect(screen.getByText('The stream has ended')).toBeInTheDocument()
  })

  it('offers to reconnect when the connection is lost', async () => {
    renderApp('/?live')
    latestSocket().send(hello)
    latestSocket().drop()
    await userEvent.click(screen.getByRole('button', { name: 'Reconnect' }))
    expect(FakeSocket.opened).toHaveLength(2)
    expect(FakeSocket.opened[0].closedByPage).toBe(true)
  })

  it('disconnects and goes back to opening a file', async () => {
    renderApp('/?live')
    await userEvent.click(screen.getByRole('button', { name: 'Disconnect' }))
    expect(latestSocket().closedByPage).toBe(true)
    expect(screen.getByText('Choose a .lcast file')).toBeInTheDocument()
  })
})
