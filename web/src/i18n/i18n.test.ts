import en from './en.json'
import ru from './ru.json'
import { detectLanguage } from './index'

type Tree = { [key: string]: string | Tree }

function keysOf(tree: Tree, prefix = ''): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === 'string' ? [prefix + key] : keysOf(value, `${prefix}${key}.`),
  )
}

describe('translations', () => {
  it('have the same keys in English and Russian', () => {
    expect(keysOf(ru).sort()).toEqual(keysOf(en).sort())
  })

  it('have no empty texts', () => {
    const empty = [...Object.values(en), ...Object.values(ru)].flatMap((section) =>
      Object.values(section).filter((text) => text.trim() === ''),
    )
    expect(empty).toEqual([])
  })
})

describe('detectLanguage', () => {
  it('takes the saved choice first', () => {
    expect(detectLanguage('en', 'ru-RU')).toBe('en')
    expect(detectLanguage('ru', 'en-US')).toBe('ru')
  })

  it('falls back to the browser language', () => {
    expect(detectLanguage(null, 'ru-RU')).toBe('ru')
    expect(detectLanguage(null, 'de-DE')).toBe('en')
  })

  it('ignores a saved value it does not know', () => {
    expect(detectLanguage('fr', 'ru')).toBe('ru')
  })
})
