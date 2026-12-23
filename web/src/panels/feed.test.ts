import type { RecordedEvent } from '../recording'
import { chatOf, killsOf, lastBefore, lineKeys } from './feed'

const who = (id: string, side = 'allies') => ({ id, name: `P${id}`, side })
const kill = (t: number, over: Record<string, unknown> = {}): RecordedEvent => ({
  type: 'kill',
  t,
  at: null,
  by: who('1'),
  to: who('2', 'axis'),
  weapon: 'M1 GARAND',
  team_kill: false,
  ...over,
})
const chat = (t: number, channel: string, text = 'hi'): RecordedEvent => ({
  type: 'chat',
  t,
  at: null,
  player: who('1'),
  channel,
  text,
})

describe('killsOf', () => {
  it('reads who killed whom with what', () => {
    expect(killsOf([kill(5)])).toEqual([
      {
        t: 5,
        killer: { id: '1', name: 'P1', side: 'allies' },
        victim: { id: '2', name: 'P2', side: 'axis' },
        weapon: 'M1 GARAND',
        teamKill: false,
      },
    ])
  })

  it('marks team kills', () => {
    expect(killsOf([kill(1, { team_kill: true })])[0].teamKill).toBe(true)
  })

  it('leaves out other events and lines that do not read as kills', () => {
    const events = [chat(1, 'team'), kill(2, { weapon: 7 }), kill(3, { by: null }), kill(4)]
    expect(killsOf(events).map((line) => line.t)).toEqual([4])
  })

  it('gives a player of an unknown side no side', () => {
    expect(killsOf([kill(1, { by: who('1', 'mars') })])[0].killer.side).toBe('none')
  })
})

describe('chatOf', () => {
  it('reads team and squad messages only', () => {
    const lines = chatOf([chat(1, 'team'), chat(2, 'unit'), chat(3, 'all'), kill(4)])
    expect(lines.map((line) => line.channel)).toEqual(['team', 'unit'])
  })

  it('puts admin camera, kicks and bans among the messages', () => {
    const base = { at: null, player: who('1') }
    const lines = chatOf([
      { ...base, type: 'admin_cam', t: 1, entered: true },
      chat(2, 'team'),
      { ...base, type: 'admin_cam', t: 3, entered: false },
      { type: 'kick', t: 4, at: null, name: 'Boris', reason: 'AFK' },
      { type: 'ban', t: 5, at: null, name: 'Carl' },
      { type: 'kick', t: 6, at: null },
      { type: 'admin_cam', t: 7, at: null, player: null, entered: true },
    ])
    expect(lines.map((line) => line.t)).toEqual([1, 2, 3, 4, 5])
    expect(lines[0]).toMatchObject({ channel: 'admin', action: 'camEntered' })
    expect(lines[2]).toMatchObject({ channel: 'admin', action: 'camLeft' })
    expect(lines[3]).toMatchObject({ action: 'kick', reason: 'AFK', player: { name: 'Boris' } })
    expect(lines[4]).toMatchObject({ action: 'ban', reason: '' })
  })

  it('keeps the text as it is', () => {
    expect(chatOf([chat(1, 'team', '<script>x</script>')])[0]).toMatchObject({
      text: '<script>x</script>',
    })
  })
})

describe('lastBefore', () => {
  const lines = [1, 2, 3, 4, 5].map((t) => ({ t }))

  it('takes the newest lines up to the moment', () => {
    expect(lastBefore(lines, 4, 2)).toEqual([{ t: 3 }, { t: 4 }])
  })

  it('takes fewer when there are fewer', () => {
    expect(lastBefore(lines, 2, 10)).toEqual([{ t: 1 }, { t: 2 }])
    expect(lastBefore(lines, 0, 10)).toEqual([])
    expect(lastBefore([], 9, 3)).toEqual([])
  })

  it('shows everything at the end', () => {
    expect(lastBefore(lines, 99, 99)).toHaveLength(5)
  })
})

describe('lineKeys', () => {
  it('gives every line its own key and keeps it when older lines leave', () => {
    const lines = [{ t: 1 }, { t: 2 }, { t: 2 }, { t: 2 }, { t: 3 }]
    const keys = lineKeys(lines)
    expect(new Set(keys).size).toBe(5)
    expect(lineKeys(lines.slice(2))).toEqual(keys.slice(2))
    expect(lineKeys([...lines, { t: 4 }]).slice(0, 5)).toEqual(keys)
  })
})
