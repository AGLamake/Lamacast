import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { MODES, type Mode, findMap, layersOf } from '../catalog'
import { modeName } from '../catalog/names'
import { MapView, type MapHandle } from '../map/MapView'
import { UNKNOWN } from '../analysis/active'
import { ALL_VISIBLE, type Marker, SIDE_COLORS, type Scene } from '../map/scene'
import { useIcons } from '../map/useIcons'
import { useMapImage } from '../map/useMapImage'

const PLAYERS = 100
const SPEED = 600 // cm per second
const ROLES = ['Rifleman', 'Medic', 'Support', 'Sniper', 'Engineer', 'TankCommander']

function walkers(count: number): Marker[] {
  return Array.from({ length: count }, (_, i) => ({
    id: String(i),
    x: (Math.random() - 0.5) * 180_000,
    y: (Math.random() - 0.5) * 180_000,
    side: i % 2 ? 'allies' : 'axis',
    name: `Player ${i}`,
    role: ROLES[i % ROLES.length],
    unit: 'ABLE',
  }))
}

/** The map with a layer picker and a hundred wandering players: a stand for looking at it. */
export function DemoMap() {
  const { t, i18n } = useTranslation()
  const { language } = i18n
  const [mode, setMode] = useState<Mode>('warfare')
  const layers = useMemo(() => layersOf(mode), [mode])
  const [layerId, setLayerId] = useState(layers[0].id)
  const layer = layers.find((candidate) => candidate.id === layerId) ?? layers[0]
  const map = findMap(layer.map)
  const image = useMapImage(map)
  const icons = useIcons()
  const [selected, setSelected] = useState<string | null>(null)
  const markers = useRef(walkers(PLAYERS))
  const handle = useRef<MapHandle>(null)
  const frameTime = useRef(0)
  const [shownTime, setShownTime] = useState(0)

  const scene = useMemo<Scene>(
    () => ({
      layer,
      orientation: map?.orientation ?? 'horizontal',
      image,
      markers: markers.current,
      icons,
      spawns: [],
      vehicles: [],
      deaths: [],
      territory: null,
      activePoints: UNKNOWN,
      visible: ALL_VISIBLE,
      colors: SIDE_COLORS,
      selected,
      language,
    }),
    [layer, map, image, icons, selected, language],
  )

  useEffect(() => {
    let last = performance.now()
    let request = requestAnimationFrame(function step(now) {
      const seconds = (now - last) / 1000
      last = now
      for (const marker of markers.current) {
        marker.x += (Math.random() - 0.5) * SPEED * seconds * 2
        marker.y += (Math.random() - 0.5) * SPEED * seconds * 2
      }
      handle.current?.invalidate()
      request = requestAnimationFrame(step)
    })
    const timer = setInterval(() => setShownTime(frameTime.current), 1000)
    return () => {
      cancelAnimationFrame(request)
      clearInterval(timer)
    }
  }, [])

  function chooseMode(next: Mode) {
    setMode(next)
    setLayerId(layersOf(next)[0].id)
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <select
          aria-label={t('demo.mode')}
          value={mode}
          onChange={(event) => chooseMode(event.target.value as Mode)}
          className="rounded border border-line bg-panel px-2 py-1"
        >
          {MODES.map((name) => (
            <option key={name} value={name}>
              {modeName(name, language)}
            </option>
          ))}
        </select>
        <select
          aria-label={t('demo.layer')}
          value={layer.id}
          onChange={(event) => setLayerId(event.target.value)}
          className="max-w-72 rounded border border-line bg-panel px-2 py-1"
        >
          {layers.map((candidate) => (
            <option key={candidate.id} value={candidate.id}>
              {candidate.id}
            </option>
          ))}
        </select>
        <span className="text-slate-400">
          {t('demo.players')}: {PLAYERS} · {t('demo.frame')}: {shownTime.toFixed(2)}
        </span>
      </div>
      <div className="min-h-0 flex-1">
        <MapView
          ref={handle}
          scene={scene}
          onFrame={(ms) => (frameTime.current = frameTime.current * 0.9 + ms * 0.1)}
          onSelect={setSelected}
        />
      </div>
    </div>
  )
}
