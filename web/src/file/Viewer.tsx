import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { findLayer, findMap } from '../catalog'
import { mapName } from '../catalog/names'
import { type ActiveTimeline, UNKNOWN, buildActiveTimeline } from '../analysis/active'
import { buildSpawnTimeline, type SpawnTimeline } from '../analysis/spawns'
import { useDisplay } from '../map/display'
import { useMapImage } from '../map/useMapImage'
import type { RecordedEvent, RecordingReader } from '../recording'
import type { MapHandle } from '../map/MapView'
import { useIcons } from '../map/useIcons'
import { ChatPanel } from '../panels/ChatPanel'
import { KillFeed } from '../panels/KillFeed'
import { downloadLog } from '../log/download'
import { Scoreboard } from '../panels/Scoreboard'
import { chatOf, killsOf, lastBefore } from '../panels/feed'
import { useHotkeys } from '../panels/useHotkeys'
import { usePanels } from '../panels/usePanels'
import { scoreMarks, type ScoreMark } from '../replay/marks'
import { Timeline } from '../replay/Timeline'
import { usePlayback } from '../replay/usePlayback'
import { VideoExport } from '../video/VideoExport'
import type { Shot } from '../video/film'
import { type Death, fadingAt, findDeaths } from './deaths'
import { MatchMap } from './MatchMap'
import { type Surrounding, covers, surrounding } from './surrounding'
import { sceneBetween } from './view'

const FEED_LINES = 30
const STEP_MS = 10_000

interface Props {
  reader: RecordingReader
  name: string
  onClose: () => void
}

/** An opened recording: the map at the chosen moment and a slider to move through the match. */
export function Viewer({ reader, name, onClose }: Props) {
  const { t, i18n } = useTranslation()
  const { language } = i18n
  const [duration, setDuration] = useState(0)
  const [time, setTime] = useState(0)
  const [frames, setFrames] = useState<Surrounding | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [timeline, setTimeline] = useState<SpawnTimeline | null>(null)
  const [active, setActive] = useState<ActiveTimeline | null>(null)
  const [display, setDisplay] = useDisplay()
  const { root, layout, board, bare, mapOnly, toggleBoard, toggleFull } = usePanels()
  const [exporting, setExporting] = useState(false)
  const [scores, setScores] = useState<ScoreMark[]>([])
  const [deaths, setDeaths] = useState<Death[] | null>(null)
  const [filming, setFilming] = useState<'closed' | 'open' | 'working'>('closed')
  const map = useRef<MapHandle>(null)
  const requested = useRef(0)
  const applied = useRef(0)
  const [events, setEvents] = useState<RecordedEvent[] | null>(null)
  const icons = useIcons()

  useEffect(() => {
    let current = true
    void reader.duration().then((value) => current && setDuration(value))
    return () => {
      current = false
    }
  }, [reader])

  useEffect(() => {
    let current = true
    void reader.events().then((value) => current && setEvents(value))
    return () => {
      current = false
    }
  }, [reader])

  useEffect(() => {
    let current = true
    void buildSpawnTimeline(reader.frames()).then((value) => current && setTimeline(value))
    return () => {
      current = false
    }
  }, [reader])

  useEffect(() => {
    let current = true
    void buildActiveTimeline(reader.frames()).then((value) => current && setActive(value))
    return () => {
      current = false
    }
  }, [reader])

  useEffect(() => {
    let current = true
    void scoreMarks(reader.frames()).then((value) => current && setScores(value))
    return () => {
      current = false
    }
  }, [reader])

  useEffect(() => {
    if (frames && covers(frames, time)) return
    const id = ++requested.current
    void surrounding(reader, time).then((value) => {
      if (id < applied.current) return
      applied.current = id
      setFrames(value)
    })
  }, [reader, time, frames])

  const playback = usePlayback(duration, time, setTime)
  const step = (direction: 1 | -1) => playback.skip(direction * STEP_MS)
  useHotkeys({ ArrowLeft: () => step(-1), ArrowRight: () => step(1) })
  const kills = useMemo(() => killsOf(events ?? []), [events])
  useEffect(() => {
    if (!events) return
    let current = true
    void findDeaths(kills, reader.frames()).then((value) => current && setDeaths(value))
    return () => {
      current = false
    }
  }, [reader, events, kills])

  const { since, speed } = playback
  const chat = useMemo(() => chatOf(events ?? []), [events])
  const frame = frames?.before ?? null
  const mapInfo = frame ? findMap(findLayer(frame.session.map)?.map ?? '') : undefined
  const image = useMapImage(mapInfo)
  const scene = useMemo(
    () =>
      sceneBetween(frames, time, {
        image,
        icons,
        selected,
        language,
        spawns: timeline?.at(time) ?? [],
        activePoints: active?.at(time) ?? UNKNOWN,
        deaths: fadingAt(deaths ?? [], time, since, speed),
        ...display,
      }),
    [
      frames,
      time,
      image,
      icons,
      selected,
      language,
      timeline,
      active,
      deaths,
      since,
      speed,
      display,
    ],
  )

  const shoot =
    timeline && active && deaths
      ? (): Shot => ({
          reader,
          view: map.current?.view() ?? null,
          display,
          selected,
          language,
          icons,
          spawns: timeline,
          active,
          deaths,
        })
      : null

  return (
    <div ref={root} className={layout}>
      <div className={mapOnly ? 'hidden' : 'flex flex-wrap items-center gap-3 text-sm'}>
        <strong>{name}</strong>
        <span className="text-slate-400">
          {reader.header.server} · {mapName(frame?.session.map ?? reader.header.map, language)}
        </span>
        {!reader.complete && <span className="text-amber-400">{t('file.cutOff')}</span>}
        <button
          type="button"
          disabled={exporting}
          title={t('log.hint')}
          onClick={() => {
            setExporting(true)
            void downloadLog(reader, name).finally(() => setExporting(false))
          }}
          className="ml-auto rounded border border-line px-3 py-1 hover:border-accent disabled:opacity-50"
        >
          {exporting ? t('log.exporting') : t('log.export')}
        </button>
        <button
          type="button"
          aria-expanded={filming !== 'closed'}
          disabled={duration === 0 || filming === 'working'}
          title={t('video.hint')}
          onClick={() => setFilming(filming === 'closed' ? 'open' : 'closed')}
          className="rounded border border-line px-3 py-1 hover:border-accent disabled:opacity-50"
        >
          {t('video.export')}
        </button>
        <button
          type="button"
          aria-pressed={board}
          title={t('board.keys')}
          onClick={toggleBoard}
          className="rounded border border-line px-3 py-1 hover:border-accent"
        >
          {board ? t('board.hide') : t('board.show')}
        </button>
        <button
          type="button"
          onClick={onClose}
          className="rounded border border-line px-3 py-1 hover:border-accent"
        >
          {t('file.close')}
        </button>
      </div>
      {filming !== 'closed' && (
        <div className={mapOnly ? 'hidden' : undefined}>
          <VideoExport
            name={name}
            duration={duration}
            time={time}
            shoot={shoot}
            onWorking={(working) => setFilming(working ? 'working' : 'open')}
          />
        </div>
      )}
      {board && <Scoreboard players={frame?.players ?? []} />}
      <div className={board ? 'hidden' : 'flex min-h-0 flex-1 gap-3'}>
        <MatchMap
          handle={map}
          scene={scene}
          frame={frame}
          onSelect={setSelected}
          display={display}
          onDisplay={setDisplay}
          bare={bare}
          onFullscreen={toggleFull}
        />
        <aside
          className={mapOnly ? 'hidden' : 'grid w-80 shrink-0 grid-rows-2 gap-3 overflow-hidden'}
        >
          <KillFeed lines={lastBefore(kills, time, FEED_LINES)} />
          <ChatPanel lines={lastBefore(chat, time, FEED_LINES)} />
        </aside>
      </div>
      {!bare && (
        <Timeline
          duration={duration}
          time={time}
          kills={kills}
          scores={scores}
          playing={playback.playing}
          speed={speed}
          onSeek={playback.seek}
          onStep={step}
          onToggle={playback.toggle}
          onSpeed={playback.setSpeed}
        />
      )}
    </div>
  )
}
