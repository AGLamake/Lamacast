import { LANGUAGES } from '../i18n'
import { MODES, loadouts, maps, roles } from './index'
import { factionName, loadoutName, mapName, modeName, roleName, weaponName } from './names'

describe('names of the game', () => {
  it('are given in the language asked for', () => {
    expect(roleName('AutomaticRifleman', 'en')).toBe('Automatic Rifleman')
    expect(roleName('AutomaticRifleman', 'ru')).toBe('Автоматчик')
    expect(loadoutName('Ambusher', 'en')).toBe('Ambusher')
    expect(loadoutName('Ambusher', 'ru')).not.toBe('Ambusher')
  })

  it('cover maps, modes, factions and weapons', () => {
    expect(mapName('FOY_warfare', 'en')).toBe('Foy')
    expect(mapName('foy_warfare', 'ru')).toBe('Фой')
    expect(modeName('offensive', 'en')).toBe('Offensive')
    expect(modeName('offensive', 'ru')).toBe('Наступление')
    expect(factionName('SOV', 'en')).toBe('SOV')
    expect(factionName('SOV', 'ru')).toBe('Советский Союз')
    expect(factionName('Soviet', 'ru')).toBe('Советский Союз')
    expect(factionName('Germany', 'ru')).toBe('Германия')
    expect(weaponName('bazooka', 'ru')).toBe('Базука')
    expect(weaponName('MP40', 'ru')).toBe('MP40')
  })

  it('are found in any spelling a recording uses', () => {
    expect(roleName('automatic rifleman', 'ru')).toBe('Автоматчик')
    expect(roleName('ArtilleryEngineer', 'en')).toBe('Operator')
    expect(loadoutName('AMBUSHER', 'en')).toBe('Ambusher')
  })

  it('stay as recorded when the catalog lacks them', () => {
    for (const language of LANGUAGES) {
      expect(roleName('Bard', language)).toBe('Bard')
      expect(loadoutName('Lute Player', language)).toBe('Lute Player')
      expect(mapName('new_map', language)).toBe('new_map')
      expect(factionName('XYZ', language)).toBe('XYZ')
      expect(weaponName('LUTE', language)).toBe('LUTE')
    }
  })

  it('are in English in a language without translations', () => {
    expect(roleName('Medic', 'de')).toBe('Medic')
    expect(loadoutName('Ambusher', 'de')).toBe('Ambusher')
  })

  it('are all translated into Russian', () => {
    for (const { allies, axis } of maps)
      for (const faction of [allies, axis])
        expect(factionName(faction, 'ru'), faction).toMatch(/[А-я]/)
    for (const mode of MODES) expect(modeName(mode, 'ru'), mode).toMatch(/[а-я]/)
    for (const { name } of roles) expect(roleName(name, 'ru'), name).toMatch(/[а-я]/)
    for (const { name } of loadouts) expect(loadoutName(name, 'ru'), name).toMatch(/[а-я]/)
  })
})
