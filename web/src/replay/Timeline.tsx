import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { clock } from '../panels/clock'
import type { KillLine } from '../panels/feed'
import { binKills, type ScoreMark } from './marks'
import { SPEEDS } from './playback'

const BINS = 120

interface Props {
  duration: number
  time: number
  kills: readonly KillLine[]
  scores: readonly ScoreMark[]
  playing: boolean
  speed: number
  onSeek: (t: number) => void
  onStep: (direction: 1 | -1) => void
  onToggle: () => void
  onSpeed: (speed: number) => void
}

const SCORE_COLOUR = { allies: 'bg-allies', axis: 'bg-axis', none: 'bg-slate-400' }

/** Play, pause, speed and the scale of the match with its kills and score changes on it. */
export function Timeline(props: Props) {
  const { t } = useTranslation()
  const { duration, time, scores, onSeek } = props
  const bins = useMemo(() => binKills(props.kills, duration, BINS), [props.kills, duration])
  const tallest = Math.max(1, ...bins.map((bin) => bin.count))
  const left = (at: number) => `${duration > 0 ? (at / duration) * 100 : 0}%`

  return (
    <div className="grid grid-cols-[auto_2.25rem_auto_3.5rem_1fr_3.5rem_auto] items-center gap-x-3 gap-y-1 text-sm">
      <div className="relative col-start-5 h-6 px-2">
        <div role="group" aria-label={t('replay.marks')} className="relative size-full">
          {bins.map((bin) => (
            <button
              key={bin.t}
              type="button"
              onClick={() => onSeek(bin.t)}
              aria-label={`${clock(bin.t)} · ${t('replay.kills', { count: bin.count })}`}
              title={`${clock(bin.t)} · ${t('replay.kills', { count: bin.count })}${
                bin.teamKills ? `, ${t('replay.teamKills', { count: bin.teamKills })}` : ''
              }`}
              style={{ left: left(bin.t), height: `${20 + (bin.count / tallest) * 80}%` }}
              className="absolute bottom-0 w-1 -translate-x-1/2 rounded-t bg-slate-500 hover:bg-white"
            />
          ))}
          {scores.map((mark) => (
            <button
              key={mark.t}
              type="button"
              onClick={() => onSeek(mark.t)}
              aria-label={`${clock(mark.t)} · ${t('replay.score', { allies: mark.allies, axis: mark.axis })}`}
              title={`${clock(mark.t)} · ${t('replay.score', { allies: mark.allies, axis: mark.axis })}`}
              style={{ left: left(mark.t) }}
              className={`absolute top-0 size-2.5 -translate-x-1/2 rotate-45 ring-1 ring-ink hover:ring-white ${SCORE_COLOUR[mark.gained]}`}
            />
          ))}
        </div>
      </div>

      <button
        type="button"
        onClick={() => props.onStep(-1)}
        aria-label={t('replay.back')}
        title={t('replay.back')}
        className="col-start-1 rounded border border-line px-2 py-1 tabular-nums hover:border-accent"
      >
        −10
      </button>
      <button
        type="button"
        onClick={props.onToggle}
        aria-label={props.playing ? t('replay.pause') : t('replay.play')}
        className="rounded border border-line px-2 py-1 hover:border-accent"
      >
        {props.playing ? '❚❚' : '▶'}
      </button>
      <button
        type="button"
        onClick={() => props.onStep(1)}
        aria-label={t('replay.forward')}
        title={t('replay.forward')}
        className="rounded border border-line px-2 py-1 tabular-nums hover:border-accent"
      >
        +10
      </button>
      <span className="tabular-nums">{clock(time)}</span>
      <input
        type="range"
        aria-label={t('file.time')}
        min={0}
        max={duration}
        step={1000}
        value={time}
        onChange={(event) => onSeek(Number(event.target.value))}
        className="accent-accent"
      />
      <span className="text-right tabular-nums text-slate-400">{clock(duration)}</span>
      <select
        aria-label={t('replay.speed')}
        value={props.speed}
        onChange={(event) => props.onSpeed(Number(event.target.value))}
        className="rounded border border-line bg-panel px-1 py-1"
      >
        {SPEEDS.map((speed) => (
          <option key={speed} value={speed}>
            ×{speed}
          </option>
        ))}
      </select>
    </div>
  )
}
