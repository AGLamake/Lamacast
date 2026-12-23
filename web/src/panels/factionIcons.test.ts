import { maps } from '../catalog'
import { factionIcon } from './factionIcons'

describe('factionIcon', () => {
  it('has an emblem for the factions of every map', () => {
    for (const { allies, axis } of maps) {
      expect(factionIcon(allies), allies).not.toBeNull()
      expect(factionIcon(axis), axis).not.toBeNull()
    }
  })

  it('knows the names of converted recordings', () => {
    expect(factionIcon('Soviet')).toBe(factionIcon('SOV'))
    expect(factionIcon('British')).toBe(factionIcon('B8A'))
  })

  it('has none for a faction it does not know', () => {
    expect(factionIcon('')).toBeNull()
    expect(factionIcon('Martians')).toBeNull()
  })
})
