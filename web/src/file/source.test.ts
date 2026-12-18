// @vitest-environment node
import { readFileSync } from 'node:fs'
import { LoadError, readFromUrl, recordingUrl } from './source'

const FIXTURES = new URL('../../../tests/fixtures/lcast/', import.meta.url)
const bytes = (name: string) => new Uint8Array(readFileSync(new URL(name, FIXTURES)))

const PAGE = 'https://lamacast.example/app/index.html'

describe('recordingUrl', () => {
  it('reads the address from ?url=', () => {
    expect(recordingUrl('?url=https://a.example/m.lcast', PAGE)?.href).toBe(
      'https://a.example/m.lcast',
    )
    expect(recordingUrl('?demo&url=http%3A%2F%2Fa.example%2Fm.lcast', PAGE)?.protocol).toBe('http:')
  })

  it('takes a relative address from the page', () => {
    expect(recordingUrl('?url=matches/m.lcast', PAGE)?.href).toBe(
      'https://lamacast.example/app/matches/m.lcast',
    )
  })

  it('is null without an address', () => {
    expect(recordingUrl('', PAGE)).toBeNull()
    expect(recordingUrl('?url=', PAGE)).toBeNull()
  })

  it.each([
    'javascript:alert(1)',
    'data:text/plain,hi',
    'file:///etc/passwd',
    'blob:x',
    'ftp://a/b',
  ])('refuses %s', (value) => {
    expect(recordingUrl(`?url=${encodeURIComponent(value)}`, PAGE)).toBeNull()
  })
})

describe('readFromUrl', () => {
  const answer = (body: BodyInit | null, status = 200) =>
    (() => Promise.resolve(new Response(body, { status }))) as typeof fetch

  it('opens a recording from an address, without cookies or referrer', async () => {
    let options: RequestInit | undefined
    const fetcher = ((_url: unknown, init?: RequestInit) => {
      options = init
      return Promise.resolve(new Response(bytes('conquest.lcast') as BlobPart))
    }) as typeof fetch
    const reader = await readFromUrl(new URL('https://a.example/m.lcast'), fetcher)
    expect(reader.header.map).toBe('CAR_L_1944_Conquest_Day')
    expect(options).toMatchObject({ credentials: 'omit', referrerPolicy: 'no-referrer' })
  })

  it('names the reason when it fails', async () => {
    const url = new URL('https://a.example/m.lcast')
    const reason = async (fetcher: typeof fetch) =>
      readFromUrl(url, fetcher).catch((error: LoadError) => error.reason)
    expect(await reason(answer('nope', 404))).toBe('http')
    expect(await reason((() => Promise.reject(new TypeError('x'))) as typeof fetch)).toBe('network')
    expect(await reason(answer('not a recording'))).toBe('format')
    expect(await reason(answer(bytes('newer.lcast') as BlobPart))).toBe('version')
  })
})
