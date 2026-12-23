import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { saveFile } from '../file/save'
import { clock } from '../panels/clock'
import { SPEEDS } from '../replay/playback'
import { type Shot, startFilm } from './film'
import { MAX_MINUTES, frameTimes, parseClock, problemOf, videoLength, videoName } from './segment'

const HEIGHTS = [720, 1080, 1440]
const USUAL_MS = 60_000

type State =
  | { status: 'idle' }
  | { status: 'working'; done: number }
  | { status: 'saved'; name: string }
  | { status: 'unsupported' | 'failed' }

interface Props {
  name: string
  duration: number
  time: number
  /** The recording as it looks right now; null until it has been read through. */
  shoot: (() => Shot) | null
  onWorking: (working: boolean) => void
}

/** Picks a part of the match and saves it as a video; the viewer stays usable meanwhile. */
export function VideoExport({ name, duration, time, shoot, onWorking }: Props) {
  const { t } = useTranslation()
  const [from, setFrom] = useState(() => clock(Math.min(time, Math.max(0, duration - USUAL_MS))))
  const [to, setTo] = useState(() => clock(Math.min(time + USUAL_MS, duration)))
  const [speed, setSpeed] = useState(1)
  const [height, setHeight] = useState(1080)
  const [state, setState] = useState<State>({ status: 'idle' })
  const job = useRef<AbortController | null>(null)

  useEffect(() => () => job.current?.abort(), [])

  const working = state.status === 'working'
  const segment = { from: parseClock(from) ?? NaN, to: parseClock(to) ?? NaN, speed }
  const problem = problemOf(segment, duration)

  async function make(shot: Shot) {
    const { signal } = (job.current = new AbortController())
    setState({ status: 'working', done: 0 })
    // Fetched on the first export: most viewers never need the encoder.
    const encoder = await import('./encode').catch(() => null)
    if (!encoder) return setState({ status: 'failed' })
    try {
      const { content, extension } = await encoder.encodeVideo({
        height,
        times: frameTimes(segment),
        draw: startFilm(shot, segment),
        onProgress: (done) => setState({ status: 'working', done }),
        signal,
      })
      const file = videoName(name, segment, extension)
      saveFile(content, file)
      setState({ status: 'saved', name: file })
    } catch (error) {
      if (signal.aborted) setState({ status: 'idle' })
      else
        setState({ status: error instanceof encoder.UnsupportedError ? 'unsupported' : 'failed' })
    }
  }

  const field = (label: string, value: string, change: (value: string) => void) => (
    <span className="flex items-center gap-1">
      <label className="flex items-center gap-2">
        {label}
        <input
          type="text"
          value={value}
          onChange={(event) => change(event.target.value)}
          className="w-20 rounded border border-line bg-panel px-2 py-1 tabular-nums"
        />
      </label>
      <button
        type="button"
        aria-label={`${label}: ${t('video.take')}`}
        title={t('video.take')}
        onClick={() => change(clock(time))}
        className="rounded border border-line px-2 py-1 hover:border-accent"
      >
        ⌖
      </button>
    </span>
  )

  return (
    <section
      aria-label={t('video.title')}
      className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded border border-line px-3 py-2 text-sm"
    >
      <fieldset disabled={working} className="flex flex-wrap items-center gap-x-4 gap-y-2">
        {field(t('video.from'), from, setFrom)}
        {field(t('video.to'), to, setTo)}
        <label className="flex items-center gap-2">
          {t('video.speed')}
          <select
            value={speed}
            onChange={(event) => setSpeed(Number(event.target.value))}
            className="rounded border border-line bg-panel px-1 py-1"
          >
            {SPEEDS.map((value) => (
              <option key={value} value={value}>
                ×{value}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2">
          {t('video.size')}
          <select
            value={height}
            onChange={(event) => setHeight(Number(event.target.value))}
            className="rounded border border-line bg-panel px-1 py-1"
          >
            {HEIGHTS.map((value) => (
              <option key={value} value={value}>
                {value}p
              </option>
            ))}
          </select>
        </label>
      </fieldset>
      {working ? (
        <>
          <progress aria-label={t('video.progress')} value={state.done} className="accent-accent" />
          <span className="tabular-nums">{Math.floor(state.done * 100)}%</span>
          <button
            type="button"
            onClick={() => job.current?.abort()}
            className="rounded border border-line px-3 py-1 hover:border-accent"
          >
            {t('video.cancel')}
          </button>
        </>
      ) : (
        <button
          type="button"
          disabled={!shoot || problem !== null}
          onClick={() => {
            if (!shoot) return
            onWorking(true)
            void make(shoot()).finally(() => onWorking(false))
          }}
          className="rounded border border-line px-3 py-1 hover:border-accent disabled:opacity-50"
        >
          {t('video.start')}
        </button>
      )}
      {problem ? (
        <span className="text-amber-400">{t(`video.${problem}`, { minutes: MAX_MINUTES })}</span>
      ) : (
        !working && (
          <span className="text-slate-400">
            {t('video.length', { length: clock(videoLength(segment)) })}
          </span>
        )
      )}
      {state.status === 'saved' && (
        <span role="status">{t('video.saved', { name: state.name })}</span>
      )}
      {(state.status === 'unsupported' || state.status === 'failed') && (
        <span role="alert" className="text-amber-400">
          {t(`video.${state.status}`)}
        </span>
      )}
    </section>
  )
}
