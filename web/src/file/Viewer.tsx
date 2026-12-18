import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { findLayer, findMap } from '../catalog'
import { buildSpawnTimeline, type SpawnTimeline } from '../analysis/spawns'
import { detectVehicles, playersInside } from '../analysis/vehicles'
import { ALL_VISIBLE, type Visible } from '../map/scene'
import { MapView, type MapHandle } from '../map/MapView'
import { useMapImage } from '../map/useMapImage'
import type { Frame, RecordedEvent, RecordingReader } from '../recording'
import { useIcons } from '../map/useIcons'
import { markersBetween } from './interpolate'
import { ChatPanel } from '../panels/ChatPanel'
import { KillFeed } from '../panels/KillFeed'
import { downloadLog } from '../log/download'
import { Scoreboard } from '../panels/Scoreboard'
import { chatOf, killsOf, lastBefore } from '../panels/feed'
import { scoreMarks, type ScoreMark } from '../replay/marks'
import { Timeline } from '../replay/Timeline'
import { usePlayback } from '../replay/usePlayback'
import { LayerToggles } from './LayerToggles'
import { sceneOf } from './scene'

const FEED_LINES = 30

interface Props {
  reader: RecordingReader
  name: string
  onClose: () => void
}

/** The frame at or before `t` and the one after it (the same one at the end of the match). */
async function surrounding(
  reader: RecordingReader,
  t: number,
): Promise<{ before: Frame; after: Frame } | null> {
  const before = await reader.frameAt(t)
  if (!before) return null
  for await (const after of reader.framesFrom(before.t + 1)) return { before, after }
  return { before, after: before }
}

/** Whether `time` lies between the two frames, or after the last one when they are the same. */
function covers({ before, after }: { before: Frame; after: Frame }, time: number): boolean {
  return time >= before.t && (time < after.t || before === after)
}

/** An opened recording: the map at the chosen moment and a slider to move through the match. */
export function Viewer({ reader, name, onClose }: Props) {
  const { t } = useTranslation()
  const [duration, setDuration] = useState(0)
  const [time, setTime] = useState(0)
  const [frames, setFrames] = useState<{ before: Frame; after: Frame } | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [timeline, setTimeline] = useState<SpawnTimeline | null>(null)
  const [visible, setVisible] = useState<Visible>(ALL_VISIBLE)
  const [board, setBoard] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [scores, setScores] = useState<ScoreMark[]>([])
  const requested = useRef(0)
  const applied = useRef(0)
  const [events, setEvents] = useState<RecordedEvent[]>([])
  const icons = useIcons()
  const handle = useRef<MapHandle>(null)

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
  const kills = useMemo(() => killsOf(events), [events])
  const chat = useMemo(() => chatOf(events), [events])
  const frame = frames?.before ?? null
  const map = frame ? findMap(findLayer(frame.session.map)?.map ?? '') : undefined
  const image = useMapImage(map)
  const scene = useMemo(() => {
    const vehicles = frame ? detectVehicles(frame.players) : []
    const inside = playersInside(vehicles)
    const moving = frames ? markersBetween(frames.before, frames.after, time) : []
    return sceneOf(frame, visible.vehicles ? moving.filter((m) => !inside.has(m.id)) : moving, {
      image,
      icons,
      selected,
      spawns: timeline?.at(time) ?? [],
      vehicles,
      visible,
    })
  }, [frame, frames, time, image, icons, selected, timeline, visible])

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <strong>{name}</strong>
        <span className="text-slate-400">
          {reader.header.server} · {map?.pretty_name ?? reader.header.map}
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
          aria-pressed={board}
          onClick={() => setBoard((value) => !value)}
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
      {board && <Scoreboard players={frame?.players ?? []} />}
      <div className={board ? 'hidden' : 'flex min-h-0 flex-1 gap-3'}>
        <div className="relative min-w-0 flex-1">
          <MapView ref={handle} scene={scene} onSelect={setSelected} />
          <LayerToggles visible={visible} onChange={setVisible} />
        </div>
        <aside className="grid w-80 shrink-0 grid-rows-2 gap-3 overflow-hidden">
          <KillFeed lines={lastBefore(kills, time, FEED_LINES)} />
          <ChatPanel lines={lastBefore(chat, time, FEED_LINES)} />
        </aside>
      </div>
      <Timeline
        duration={duration}
        time={time}
        kills={kills}
        scores={scores}
        playing={playback.playing}
        speed={playback.speed}
        onSeek={setTime}
        onToggle={playback.toggle}
        onSpeed={playback.setSpeed}
      />
    </div>
  )
}
