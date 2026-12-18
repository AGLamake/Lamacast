import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { findLayer, findMap } from '../catalog'
import { MapView, type MapHandle } from '../map/MapView'
import { useMapImage } from '../map/useMapImage'
import type { Frame, RecordingReader } from '../recording'
import { sceneOf } from './scene'

interface Props {
  reader: RecordingReader
  name: string
  onClose: () => void
}

function clock(ms: number): string {
  const seconds = Math.floor(ms / 1000)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${Math.floor(seconds / 3600)}:${pad(Math.floor(seconds / 60) % 60)}:${pad(seconds % 60)}`
}

/** An opened recording: the map at the chosen moment and a slider to move through the match. */
export function Viewer({ reader, name, onClose }: Props) {
  const { t } = useTranslation()
  const [duration, setDuration] = useState(0)
  const [time, setTime] = useState(0)
  const [frame, setFrame] = useState<Frame | null>(null)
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
    void reader.frameAt(time).then((value) => current && setFrame(value))
    return () => {
      current = false
    }
  }, [reader, time])

  const map = frame ? findMap(findLayer(frame.session.map)?.map ?? '') : undefined
  const image = useMapImage(map)
  const scene = useMemo(() => sceneOf(frame, image), [frame, image])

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
          onClick={onClose}
          className="ml-auto rounded border border-line px-3 py-1 hover:border-accent"
        >
          {t('file.close')}
        </button>
      </div>
      <div className="min-h-0 flex-1">
        <MapView ref={handle} scene={scene} />
      </div>
      <label className="flex items-center gap-3 text-sm">
        <span className="tabular-nums">{clock(time)}</span>
        <input
          type="range"
          aria-label={t('file.time')}
          min={0}
          max={duration}
          step={1000}
          value={time}
          onChange={(event) => setTime(Number(event.target.value))}
          className="flex-1 accent-accent"
        />
        <span className="tabular-nums text-slate-400">{clock(duration)}</span>
      </label>
    </div>
  )
}
