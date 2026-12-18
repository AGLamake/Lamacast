import { allWeapons } from '../catalog'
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

describe('weapon icons for the whole catalog', () => {
  it('gives every weapon the game or its kind draws an icon', () => {
    const bare = allWeapons()
      .filter((w) => !weaponIcon(w.id, w.name, w.kind))
      .map((w) => w.id)
    expect(bare).toEqual([])
  })

  it("prefers the weapon's own picture over the one of its kind", () => {
    expect(weaponIcon('MK2 GRENADE', 'MK2 GRENADE', 'Grenade')).toMatch(/MK2/)
  })

  it('falls back to the kind for tank guns', () => {
    expect(weaponIcon('75MM CANNON [M3 GUN]', '', 'Tank Cannon')).not.toBeNull()
  })
})
