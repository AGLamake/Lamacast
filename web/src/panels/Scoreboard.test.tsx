import { fireEvent, render, screen, within } from '@testing-library/react'
import { I18nextProvider } from 'react-i18next'
import i18n from '../i18n'
import type { PlayerRow } from '../recording'
import { Scoreboard } from './Scoreboard'

function player(id: string, side: string, unit: string, kills: number, deaths: number): PlayerRow {
  return {
    id,
    name: `P-${id}`,
    side,
    faction: '',
    clantag: '',
    unit,
    role: 'Rifleman',
    loadout: '',
    level: 1,
    kills,
    deaths,
    team_kills: 0,
    vehicles_destroyed: 0,
    combat_score: kills * 10,
    offense_score: 0,
    defense_score: 0,
    support_score: 0,
    pos: null,
  } as PlayerRow
}

const PLAYERS = [
  player('1', 'allies', 'ABLE', 5, 1),
  player('2', 'allies', 'ABLE', 2, 0),
  player('3', 'allies', 'BAKER', 9, 3),
  player('4', 'axis', 'ABLE', 1, 4),
  player('5', 'allies', '', 0, 0),
]

const show = () =>
  render(
    <I18nextProvider i18n={i18n}>
      <Scoreboard players={PLAYERS} />
    </I18nextProvider>,
  )

const squads = (side: string) =>
  [...within(screen.getByRole('region', { name: side })).getAllByRole('rowgroup')]
    .map((group) => group.getAttribute('data-squad'))
    .filter((unit) => unit !== null)

beforeEach(() => i18n.changeLanguage('en'))

describe('Scoreboard', () => {
  it('splits the players by side and squad and totals each side', () => {
    show()
    const allies = within(screen.getByRole('region', { name: 'Allies' }))
    expect(allies.getByText(/4 players/)).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Axis' })).getByText(/1 players/)).toBeTruthy()
    expect(squads('Allies')).toEqual(expect.arrayContaining(['ABLE', 'BAKER', '']))
    const total = allies.getByText('Σ').closest('tr')!
    expect(
      within(total)
        .getAllByRole('cell')
        .map((c) => c.textContent),
    ).toEqual(expect.arrayContaining(['16', '4', '4.00']))
  })

  it('orders squads by a clicked column, and flips on the second click', () => {
    show()
    const allies = within(screen.getByRole('region', { name: 'Allies' }))
    fireEvent.click(allies.getByRole('button', { name: /^K( [▲▼])?$/ }))
    expect(squads('Allies').filter(Boolean)).toEqual(['BAKER', 'ABLE'])
    fireEvent.click(allies.getByRole('button', { name: /^K( [▲▼])?$/ }))
    expect(squads('Allies').filter(Boolean)).toEqual(['ABLE', 'BAKER'])
  })

  it('keeps the players without a squad last', () => {
    show()
    expect(squads('Allies').at(-1)).toBe('')
  })

  it('sorts the players inside a squad by name', () => {
    show()
    const allies = within(screen.getByRole('region', { name: 'Allies' }))
    fireEvent.click(allies.getByRole('button', { name: 'Player' }))
    const able = allies
      .getAllByRole('rowgroup')
      .find((g) => g.getAttribute('data-squad') === 'ABLE')!
    expect(
      within(able)
        .getAllByText(/^P-/)
        .map((n) => n.textContent),
    ).toEqual(['P-1', 'P-2'])
  })
})
