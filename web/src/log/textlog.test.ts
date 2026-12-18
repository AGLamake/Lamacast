// @vitest-environment node
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { RecordingReader } from '../recording'
import { logName } from './download'
import { renderLog, stamp } from './textlog'

const LCAST = resolve(dirname(fileURLToPath(import.meta.url)), '../../../tests/fixtures/lcast')
const open = async (name: string) =>
  RecordingReader.open(new Uint8Array(readFileSync(resolve(LCAST, `${name}.lcast`))))
const expected = (name: string) =>
  readFileSync(resolve(LCAST, `${name}.log.txt`), 'utf-8')
    .trimEnd()
    .split('\n')

describe('the text log', () => {
  it.each(['warfare', 'field', 'events'])(
    'is the same as the one Python writes for %s',
    async (name) => {
      expect(await renderLog(await open(name), 0)).toEqual(expected(name))
    },
  )

  it('shifts the times to the asked zone', async () => {
    const lines = await renderLog(await open('warfare'), 180)
    expect(lines[1].startsWith('01:13:25 - Wed, Nov 15\tKILL')).toBe(true)
  })

  it('writes the time column as the export does', () => {
    expect(stamp(Date.UTC(2026, 10, 29, 19, 4, 42, 999), 0)).toBe('19:04:42 - Sun, Nov 29')
  })
})

describe('the name of the log file', () => {
  it('replaces the extension of the recording', () => {
    expect(logName('match_foy.lcast')).toBe('match_foy.log.txt')
    expect(logName('a.b.lcast')).toBe('a.b.log.txt')
    expect(logName('noext')).toBe('noext.log.txt')
  })
})
