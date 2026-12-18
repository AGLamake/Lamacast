import { roles } from '../catalog'
import { iconNames, roleIcon } from './icons'

describe('role icons', () => {
  it('has an icon for every role of the game', () => {
    for (const role of roles) {
      const icon = roleIcon(role.name)
      expect(icon, role.name).not.toBeNull()
      expect(iconNames()).toContain(icon)
    }
  })

  it('finds the icon by the older names too, in any spelling', () => {
    expect(roleIcon('Operator')).toBe('artilleryengineer')
    expect(roleIcon('Gunner')).toBe('artillerysupport')
    expect(roleIcon('ArtilleryEngineer')).toBe('artilleryengineer')
    expect(roleIcon('heavy machine gunner')).toBe('heavymachinegunner')
    expect(roleIcon('TANKCOMMANDER')).toBe('tankcommander')
  })

  it('has no icon for a role it does not know', () => {
    expect(roleIcon('Bard')).toBeNull()
    expect(roleIcon('')).toBeNull()
  })
})

describe('spawn icons', () => {
  it('has the garrison and the outpost, as the game draws them', () => {
    expect(iconNames()).toEqual(expect.arrayContaining(['garrison', 'outpost']))
  })
})
