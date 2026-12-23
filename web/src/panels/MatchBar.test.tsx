import { act, render, screen } from '@testing-library/react'
import { I18nextProvider } from 'react-i18next'
import i18n from '../i18n'
import type { SessionRow } from '../recording'
import { MatchBar } from './MatchBar'

const warfare: SessionRow = {
  server: 'Test server',
  map: 'foy_warfare',
  mode: 'warfare',
  allied_faction: 'US',
  axis_faction: 'GER',
  allied_score: 3,
  axis_score: 2,
  morale: null,
  match_time: 5400,
  remaining_time: 4205,
  allied_players: 48,
  axis_players: 47,
  max_players: 100,
  queue: 0,
  max_queue: 6,
}

function show(change: Partial<SessionRow> = {}) {
  render(
    <I18nextProvider i18n={i18n}>
      <MatchBar session={{ ...warfare, ...change }} />
    </I18nextProvider>,
  )
  return screen.getByRole('region', { name: 'Match' })
}

beforeEach(() => i18n.changeLanguage('en'))

describe('MatchBar', () => {
  it('shows the factions, the score and the time left', () => {
    const bar = show()
    expect(bar).toHaveTextContent('US3 – 2GER')
    expect(bar).toHaveTextContent('1:10:05')
    expect(bar).not.toHaveTextContent('morale')
  })

  it('shows morale instead of the score in Conquest', () => {
    const bar = show({ map: 'CAR_L_1944_Conquest_Day', mode: 'conquest', morale: [1250, 940, 870] })
    expect(bar).toHaveTextContent('940 – 870')
    expect(bar).toHaveTextContent('morale')
  })

  it('takes the factions from the map when the server does not name them', () => {
    const unnamed = { allied_faction: '', axis_faction: '' }
    expect(show({ ...unnamed, map: 'kharkov_warfare' })).toHaveTextContent('SOV3 – 2GER')
  })

  it('names the factions in the language of the interface', async () => {
    const bar = show()
    await act(() => i18n.changeLanguage('ru'))
    expect(bar).toHaveTextContent('США3 – 2Германия')
  })

  it('draws the emblems of both factions', () => {
    const emblems = (bar: HTMLElement) => [...bar.querySelectorAll('img')].map((img) => img.src)
    expect(emblems(show())).toEqual([
      expect.stringContaining('us.png'),
      expect.stringContaining('german.png'),
    ])
  })

  it('names the sides on an unknown map', () => {
    const bar = show({ allied_faction: '', axis_faction: '', map: 'new_map' })
    expect(bar).toHaveTextContent('Allies3 – 2Axis')
    expect(bar.querySelector('img')).toBeNull()
  })

  it('hides the time when it is not known', () => {
    expect(show({ remaining_time: 0 })).not.toHaveTextContent('0:00:00')
  })
})
