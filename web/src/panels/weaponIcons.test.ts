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

  it('tells the medical supplies and the ammunition boxes apart', () => {
    const boxes = ['SUPPLIES', 'MEDICAL SUPPLIES', 'SMALL AMMUNITION BOX', 'EXPLOSIVE AMMO BOX']
    const icons = boxes.map((id) => weaponIcon(id, '', 'Supplies'))
    expect(new Set(icons).size).toBe(boxes.length)
  })

  it('falls back to the kind for tank guns', () => {
    expect(weaponIcon('75MM CANNON [M3 GUN]', '', 'Tank Cannon')).not.toBeNull()
  })
})

describe('weapons carried by a vehicle', () => {
  it('draws a tank gun as the tank that fired it', () => {
    const tiger = weaponIcon('Sd.Kfz.181 Tiger 1', '', 'Roadkill')
    expect(tiger).not.toBeNull()
    expect(weaponIcon('88 KWK 36 L/56 [Sd.Kfz.181 Tiger 1]', '', 'Tank Cannon')).toBe(tiger)
    expect(weaponIcon('COAXIAL MG34 [Sd.Kfz.181 Tiger 1]', '', 'Tank Coaxial MG')).toBe(tiger)
  })

  it('knows the Brummbar under both of its names', () => {
    expect(weaponIcon('StuH 43 L/12 [Strumpanzer IV Brummbar]', '', 'Tank Cannon')).toBe(
      weaponIcon('Sturmpanzer IV', '', 'Roadkill'),
    )
  })

  it('draws a tank machine gun without a vehicle as the gun', () => {
    expect(weaponIcon('COAXIAL DT', '', 'Tank Coaxial MG')).toBe(weaponIcon('DP-27'))
    expect(weaponIcon('HULL M1919', '', 'Tank Hull MG')).toBe(weaponIcon('BROWNING M1919'))
  })
})
