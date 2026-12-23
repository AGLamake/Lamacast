import { act, render, screen } from '@testing-library/react'
import { I18nextProvider } from 'react-i18next'
import i18n from '../i18n'
import type { PlayerRow } from '../recording'
import { PlayerCard, PlayerTooltip } from './PlayerCard'
import { Scoreboard } from './Scoreboard'

function player(id: string, role: string, loadout: string): PlayerRow {
  return {
    id,
    name: `P-${id}`,
    side: 'allies',
    unit: 'ABLE',
    role,
    loadout,
    level: 5,
    kills: 0,
    deaths: 0,
    pos: null,
  } as PlayerRow
}

const medic = player('1', 'Medic', 'Corpsman')
const stranger = player('2', 'Bard', 'Lute Player')

const show = (node: React.ReactNode) =>
  render(<I18nextProvider i18n={i18n}>{node}</I18nextProvider>)
const speak = (language: string) => act(() => i18n.changeLanguage(language))

beforeEach(() => speak('en'))
afterEach(() => speak('en'))

describe('roles and loadouts', () => {
  it('follow the language in the card of a player', async () => {
    show(<PlayerCard player={medic} onFollow={() => {}} onClose={() => {}} />)
    const card = screen.getByRole('region')
    expect(card).toHaveTextContent('Medic · ABLE')
    expect(card).toHaveTextContent('Corpsman')
    await speak('ru')
    expect(card).toHaveTextContent('Медик · ABLE')
    expect(card).toHaveTextContent('Санитар')
  })

  it('follow the language in the tooltip of a crew and in the scoreboard', async () => {
    show(
      <>
        <PlayerTooltip players={[medic, stranger]} />
        <Scoreboard players={[medic, stranger]} />
      </>,
    )
    expect(screen.getByTitle('P-1 · Medic')).toBeInTheDocument()
    await speak('ru')
    expect(screen.getByText('Медик · 0/0')).toBeInTheDocument()
    expect(screen.getByTitle('P-1 · Медик')).toBeInTheDocument()
  })

  it('are shown as recorded when the game has no such thing', async () => {
    show(<PlayerCard player={stranger} onFollow={() => {}} onClose={() => {}} />)
    await speak('ru')
    expect(screen.getByRole('region')).toHaveTextContent('Bard · ABLE')
    expect(screen.getByRole('region')).toHaveTextContent('Lute Player')
  })
})
