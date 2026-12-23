import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { I18nextProvider } from 'react-i18next'
import i18n from '../i18n'
import { ChatPanel } from './ChatPanel'
import { KillFeed } from './KillFeed'
import type { AdminLine, ChatLine, KillLine } from './feed'

const allies = { id: '1', name: 'Anna', side: 'allies' as const }
const axis = { id: '2', name: 'Xaver', side: 'axis' as const }

const wrap = (node: React.ReactNode) =>
  render(<I18nextProvider i18n={i18n}>{node}</I18nextProvider>)

beforeEach(() => i18n.changeLanguage('en'))

describe('KillFeed', () => {
  const kills: KillLine[] = [
    { t: 5000, killer: allies, victim: axis, weapon: 'M1 GARAND', teamKill: false },
    {
      t: 65_000,
      killer: allies,
      victim: { ...allies, id: '3', name: 'Bob' },
      weapon: 'MG42',
      teamKill: true,
    },
    { t: 70_000, killer: axis, victim: allies, weapon: 'UNLISTED GUN 9000', teamKill: false },
  ]

  it('shows the weapon of every kill, even one the catalog does not list', () => {
    wrap(<KillFeed lines={kills} />)
    const rows = screen.getAllByRole('listitem')
    expect(rows).toHaveLength(3)
    expect(within(rows[0]).getByText('M1 Garand')).toBeInTheDocument()
    expect(within(rows[1]).getByText('MG42')).toBeInTheDocument()
    expect(within(rows[2]).getByText('UNLISTED GUN 9000')).toBeInTheDocument()
  })

  it('names the weapons in the language of the interface', async () => {
    const roadkill = { ...kills[0], weapon: 'Sd.Kfz.171 Panther' }
    wrap(<KillFeed lines={[...kills, { ...kills[0], weapon: 'BAZOOKA' }, roadkill]} />)
    await act(() => i18n.changeLanguage('ru'))
    const rows = screen.getAllByRole('listitem')
    expect(within(rows[2]).getByText('UNLISTED GUN 9000')).toBeInTheDocument()
    expect(within(rows[3]).getByText('Базука')).toBeInTheDocument()
    expect(within(rows[4]).getByText('Sd.Kfz. 171 «Пантера»')).toBeInTheDocument()
  })

  it('shows who killed whom, with the time, and marks team kills', () => {
    wrap(<KillFeed lines={kills} />)
    const [first, second] = screen.getAllByRole('listitem')
    expect(first).toHaveTextContent('0:00:05AnnaM1 GarandXaver')
    expect(second).toHaveTextContent('0:01:05')
    expect(within(second).getByText('team kill')).toBeInTheDocument()
    expect(within(first).queryByText('team kill')).toBeNull()
  })

  it('draws the picture of a weapon that has one', () => {
    wrap(<KillFeed lines={kills} />)
    const rows = screen.getAllByRole('listitem')
    expect(rows[0].querySelector('img')).not.toBeNull()
    expect(rows[2].querySelector('img')).toBeNull()
  })

  it('says so when there are no kills yet', () => {
    wrap(<KillFeed lines={[]} />)
    expect(screen.getByText('No kills yet')).toBeInTheDocument()
  })
})

describe('ChatPanel', () => {
  const lines: ChatLine[] = [
    { t: 1000, player: allies, channel: 'team', text: 'attack A' },
    { t: 2000, player: axis, channel: 'unit', text: 'on my way' },
    { t: 3000, player: allies, channel: 'unit', text: '<b>hold</b>' },
  ]

  it('shows every message at first', () => {
    wrap(<ChatPanel lines={lines} />)
    expect(screen.getAllByRole('listitem')).toHaveLength(3)
  })

  it('shows only the chosen channel', async () => {
    wrap(<ChatPanel lines={lines} />)
    await userEvent.click(screen.getByRole('radio', { name: 'Squad' }))
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(screen.queryByText(/attack A/)).toBeNull()
    await userEvent.click(screen.getByRole('radio', { name: 'Team' }))
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(screen.getByText(/attack A/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: 'All' }))
    expect(screen.getAllByRole('listitem')).toHaveLength(3)
  })

  it('marks what the admins did and keeps it out of the channels', async () => {
    const boris = { id: '', name: 'Boris', side: 'none' as const }
    const admin: AdminLine[] = [
      { t: 4000, player: allies, channel: 'admin', action: 'camEntered', reason: '' },
      { t: 5000, player: boris, channel: 'admin', action: 'kick', reason: 'AFK' },
    ]
    wrap(<ChatPanel lines={[...lines, ...admin]} />)
    const rows = screen.getAllByRole('listitem')
    expect(rows[3]).toHaveTextContent('0:00:04 [Admin] Anna: entered admin camera')
    expect(rows[4]).toHaveTextContent('0:00:05 [Admin] Boris: kicked (AFK)')
    await userEvent.click(screen.getByRole('radio', { name: 'Team' }))
    expect(screen.queryByText(/Boris/)).toBeNull()
  })

  it('shows text as text, not as markup', () => {
    wrap(<ChatPanel lines={lines} />)
    expect(screen.getByText(/<b>hold<\/b>/)).toBeInTheDocument()
  })

  it('says so when a channel is silent', async () => {
    wrap(<ChatPanel lines={[lines[0]]} />)
    await userEvent.click(screen.getByRole('radio', { name: 'Squad' }))
    expect(screen.getByText('No messages')).toBeInTheDocument()
  })
})
