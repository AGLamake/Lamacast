import { LANGUAGES } from '../i18n'
import { loadouts, roles } from './index'
import { loadoutName, roleName } from './names'

describe('names of the game', () => {
  it('are given in the language asked for', () => {
    expect(roleName('AutomaticRifleman', 'en')).toBe('Automatic Rifleman')
    expect(roleName('AutomaticRifleman', 'ru')).toBe('Автоматчик')
    expect(loadoutName('Ambusher', 'en')).toBe('Ambusher')
    expect(loadoutName('Ambusher', 'ru')).not.toBe('Ambusher')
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
    }
  })

  it('are in English in a language without translations', () => {
    expect(roleName('Medic', 'de')).toBe('Medic')
    expect(loadoutName('Ambusher', 'de')).toBe('Ambusher')
  })

  it('are all translated into Russian', () => {
    for (const { name } of roles) expect(roleName(name, 'ru'), name).toMatch(/[а-я]/)
    for (const { name } of loadouts) expect(loadoutName(name, 'ru'), name).toMatch(/[а-я]/)
  })
})
