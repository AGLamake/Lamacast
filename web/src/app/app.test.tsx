import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { I18nextProvider } from 'react-i18next'
import { App } from '../App'
import i18n from '../i18n'
import { appLink, recordingUrl, socketUrl, type Status } from './control'

type Message = Record<string, unknown>

/** A socket the test answers for the core: it keeps what the page sent. */
class FakeSocket {
  static opened: FakeSocket[] = []
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  sent: Message[] = []
  closedByPage = false
  readonly url: string

  constructor(url: URL | string) {
    this.url = String(url)
    FakeSocket.opened.push(this)
  }

  send(text: string) {
    this.sent.push(JSON.parse(text) as Message)
  }

  receive(message: Message) {
    act(() => this.onmessage?.({ data: JSON.stringify(message) }))
  }

  /** Answer the last request with this op. */
  reply(op: string, result: unknown = null) {
    const request = this.sent.filter((message) => message.op === op).pop()
    if (!request) throw new Error(`no ${op} request`)
    this.receive({ type: 'reply', id: request.id, result })
  }

  fail(op: string, error: string) {
    const request = this.sent.filter((message) => message.op === op).pop()
    this.receive({ type: 'reply', id: request?.id, error })
  }

  drop() {
    act(() => this.onclose?.())
  }

  close() {
    this.closedByPage = true
  }
}

const socketTo = (path: string) => FakeSocket.opened.filter((s) => s.url.includes(path)).pop()!
const control = () => socketTo('/control')

const home: Status = { live: null, recording: null }
const server = { id: 'a1', name: 'Main', kind: 'rcon', address: '203.0.113.5:7779' }

function status(value: Status) {
  control().receive({ type: 'status', ...value })
}

async function openHome(servers: unknown[] = [], recordings: unknown[] = []) {
  history.replaceState(null, '', '/?app#token=t0k')
  render(
    <I18nextProvider i18n={i18n}>
      <App />
    </I18nextProvider>,
  )
  status(home)
  await waitFor(() => expect(control().sent.map((m) => m.op)).toContain('recordings'))
  control().reply('connections', servers)
  control().reply('recordings', recordings)
}

describe('links of the app', () => {
  it('is the app only when opened by it', () => {
    expect(appLink({ search: '', hash: '#token=x', host: 'h:1', protocol: 'http:' })).toBeNull()
    const link = appLink({ search: '?app', hash: '#token=x', host: 'h:1', protocol: 'http:' })
    expect(link).toEqual({ host: 'h:1', secure: false, token: 'x' })
    expect(socketUrl(link!, 'control').href).toBe('ws://h:1/control?token=x')
    expect(recordingUrl(link!, 'match 1.lcast').href).toBe(
      'http://h:1/recordings/match%201.lcast?token=x',
    )
  })
})

describe('the desktop app', () => {
  beforeEach(async () => {
    FakeSocket.opened = []
    vi.stubGlobal('WebSocket', FakeSocket)
    await i18n.changeLanguage('en')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    history.replaceState(null, '', '/')
  })

  it('talks to the core with the token of this start and drops it from the address bar', async () => {
    await openHome()
    expect(control().url).toBe(`ws://${location.host}/control?token=t0k`)
    expect(location.hash).toBe('')
    expect(screen.getByText('No saved servers yet.')).toBeInTheDocument()
    expect(screen.getByText('No recordings yet.')).toBeInTheDocument()
  })

  it('saves a server without ever showing its password again', async () => {
    await openHome()
    await userEvent.click(screen.getByRole('button', { name: 'Add a server' }))
    const form = screen.getByRole('form', { name: 'Add a server' })
    await userEvent.type(within(form).getByLabelText('Name'), 'Main')
    await userEvent.type(within(form).getByLabelText('Address'), '203.0.113.5:7779')
    await userEvent.type(within(form).getByLabelText('RCON password'), 'pw')
    await userEvent.click(within(form).getByRole('button', { name: 'Save' }))
    expect(control().sent.pop()).toMatchObject({
      op: 'save',
      connection: { name: 'Main', kind: 'rcon', address: '203.0.113.5:7779', secret: 'pw' },
    })
    control().receive({ type: 'reply', id: control().sent.length + 1, result: server })
    await waitFor(() => expect(control().sent.at(-1)?.op).toBe('connections'))
    control().reply('connections', [server])
    expect(await screen.findByText('203.0.113.5:7779')).toBeInTheDocument()
    expect(screen.queryByRole('form')).toBeNull()
  })

  it('shows why a server was not saved', async () => {
    await openHome()
    await userEvent.click(screen.getByRole('button', { name: 'Add a server' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    control().fail('save', 'the connection needs a name')
    expect(await screen.findByText('the connection needs a name')).toBeInTheDocument()
  })

  it('connects, watches, records and goes back to the list', async () => {
    await openHome([server])
    await userEvent.click(await screen.findByRole('button', { name: 'Connect' }))
    expect(control().sent.at(-1)).toMatchObject({ op: 'connect', connection: 'a1' })

    status({ live: { name: 'Main', state: 'connecting' }, recording: null })
    expect(screen.getByText('Connecting to Main…')).toBeInTheDocument()

    status({ live: { name: 'Main', state: 'live', session: 1 }, recording: null })
    expect(socketTo('/stream').url).toBe(`ws://${location.host}/stream?token=t0k`)
    await userEvent.click(screen.getByRole('button', { name: 'Record' }))
    expect(control().sent.at(-1)?.op).toBe('record')

    status({
      live: { name: 'Main', state: 'live', session: 1 },
      recording: { name: 'm', started: 0 },
    })
    expect(screen.getByText(/Recording/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Stop recording' }))
    expect(control().sent.at(-1)?.op).toBe('stop_recording')

    await userEvent.click(screen.getByRole('button', { name: 'Disconnect' }))
    expect(control().sent.at(-1)?.op).toBe('disconnect')
    status(home)
    expect(socketTo('/stream').closedByPage).toBe(true)
    expect(screen.getByRole('region', { name: 'Servers' })).toBeInTheDocument()
  })

  it('says why it could not connect', async () => {
    await openHome([server])
    await userEvent.click(await screen.findByRole('button', { name: 'Connect' }))
    control().fail('connect', 'the server rejected the RCON password')
    expect(await screen.findByText('the server rejected the RCON password')).toBeInTheDocument()
  })

  it('opens a recording from the core with the token', async () => {
    const fetch = vi.fn(() => Promise.reject(new Error('offline')))
    vi.stubGlobal('fetch', fetch)
    const recording = { name: 'match_1.lcast', size: 12_000_000, modified: 0 }
    await openHome([], [recording])
    await userEvent.click(await screen.findByRole('button', { name: 'Open match_1.lcast' }))
    expect(String((fetch.mock.calls[0] as unknown[])[0])).toBe(
      `http://${location.host}/recordings/match_1.lcast?token=t0k`,
    )
  })

  it('asks before deleting a server', async () => {
    const confirm = vi.fn(() => false)
    vi.stubGlobal('confirm', confirm)
    await openHome([server])
    await userEvent.click(await screen.findByRole('button', { name: 'Delete' }))
    expect(confirm).toHaveBeenCalled()
    expect(control().sent.map((m) => m.op)).not.toContain('delete')
  })

  it('says when the core is gone', async () => {
    await openHome()
    control().drop()
    expect(screen.getByText(/core is not answering/)).toBeInTheDocument()
  })
})
