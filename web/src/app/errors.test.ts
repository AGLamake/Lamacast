import i18n from '../i18n'
import { errorText } from './errors'

const FROM_THE_CORE = [
  'cannot connect to the server: TimeoutError',
  'the server rejected the RCON password',
  'the server refused the request (status 500)',
  'cannot reach CRCON: URLError',
  'CRCON rejected the token',
  'the CRCON token lacks can_view_gamestate, can_view_recent_logs',
  'the CRCON token may not use get_gamestate',
  'CRCON redirects elsewhere: give its final address',
  'CRCON v11.5.0 is too old: 11.6.0 or newer is needed',
  'CRCON v12.0.0 sends broken player data: please update it',
  'CRCON refused get_version (status 502)',
  'CRCON could not answer get_gamestate',
  'CRCON sent a broken answer for get_version',
  'the connection needs a name',
  'the connection needs a password or token',
  'an RCON address is host:port',
  'a CRCON address starts with http:// or https://',
  'this connection has expired: ask for a new one',
  'the password needs at least 8 characters',
  'this is not a connection exported from Lamacast',
  'the exported text is damaged or incomplete',
  'wrong password, or the exported text is damaged',
]

describe('errorText', () => {
  it.each(FROM_THE_CORE)('has a Russian text for "%s"', (message) => {
    const text = errorText(i18n.getFixedT('ru'), message)
    expect(text).toMatch(/[а-я]/)
    expect(text).not.toContain('{{')
  })

  it('keeps the part that varies', () => {
    const lacks = 'the CRCON token lacks can_view_gamestate'
    expect(errorText(i18n.getFixedT('ru'), lacks)).toContain('can_view_gamestate')
  })

  it('shows an unknown error as it came', () => {
    expect(errorText(i18n.getFixedT('ru'), 'disk is full')).toBe('disk is full')
  })
})
