import { DEFAULT_DISPLAY, parseDisplay } from './display'

describe('parseDisplay', () => {
  it('starts with the defaults', () => {
    expect(parseDisplay(null)).toEqual(DEFAULT_DISPLAY)
  })

  it('takes what was saved', () => {
    const saved = { visible: { vehicles: false }, colors: { axis: '#00ff00' } }
    const { visible, colors } = parseDisplay(JSON.stringify(saved))
    expect(visible).toEqual({ ...DEFAULT_DISPLAY.visible, vehicles: false })
    expect(colors).toEqual({ ...DEFAULT_DISPLAY.colors, axis: '#00ff00' })
  })

  it.each(['{broken', '7', '{"visible":{"players":"no"},"colors":{"allies":"red"}}'])(
    'ignores %s',
    (saved) => expect(parseDisplay(saved)).toEqual(DEFAULT_DISPLAY),
  )
})
