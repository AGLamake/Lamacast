import { weaponIcon } from './weaponIcons'

describe('weaponIcon', () => {
  it('finds the picture by the logged id, in any letter case', () => {
    expect(weaponIcon('M1 GARAND')).toMatch(/M1 GARAND|M1%20GARAND/)
    expect(weaponIcon('m1 garand')).toBe(weaponIcon('M1 GARAND'))
  })

  it('does not mind spaces and slashes', () => {
    expect(weaponIcon('PPSH 41 W DRUM')).toBe(weaponIcon('PPSH 41 WDRUM'))
    expect(weaponIcon('PPSH 41 W/DRUM')).toBe(weaponIcon('PPSH 41 WDRUM'))
  })

  it('falls back to the catalog name, and gives null for a weapon without a picture', () => {
    expect(weaponIcon('some id', 'M1 Garand')).not.toBeNull()
    expect(weaponIcon('NO SUCH WEAPON')).toBeNull()
  })
})
