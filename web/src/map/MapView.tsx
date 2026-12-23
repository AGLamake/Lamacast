import { type Ref, useEffect, useEffectEvent, useImperativeHandle, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import {
  type Camera,
  type Viewport,
  centerOn,
  centeredCamera,
  fitScale,
  limit,
  panBy,
  zoomAt,
  zoomLevel,
} from './camera'
import { nearestTo } from './pick'
import { type Ctx, drawMap } from './renderer'
import type { Scene } from './scene'

export interface MapHandle {
  /** Draw again on the next frame; call it after changing the scene in place. */
  invalidate(): void
  center(): void
  /** Bring the camera back to the selected player and keep it there. */
  follow(): void
  /** What the camera shows now, or null while the map is hidden. */
  view(): Viewpoint | null
}

/** A camera without the size of its screen, to show the same place on another one. */
export interface Viewpoint {
  x: number
  y: number
  /** Compared with the whole map in view, which is 1. */
  zoom: number
  /** Whether the camera moves with the selected player. */
  following: boolean
}

/** The players under the pointer, where it is and how big the map is, in screen pixels. */
export interface Hover {
  ids: string[]
  x: number
  y: number
  width: number
  height: number
}

interface Props {
  scene: Scene
  ref?: Ref<MapHandle>
  /** Called after each drawn frame with the time it took, in milliseconds. */
  onFrame?: (milliseconds: number) => void
  /** A click on a player gives their id and centres the map on them; a click elsewhere gives null. */
  onSelect?: (id: string | null) => void
  /** A player, or the crew of a vehicle, came under the pointer or left it. */
  onHover?: (hover: Hover | null) => void
  /** Without the zoom buttons. */
  bare?: boolean
  /** Without the frame and the ground behind the map, to lay it over something else. */
  transparent?: boolean
  /** Adds a button for the full screen. */
  onFullscreen?: () => void
}

const WHEEL_STEP = 0.0015
const BUTTON_STEP = 1.5
const CLICK_REACH = 14
const HOVER_REACH = 10
const CLICK_DRIFT = 4
const FOLLOW_ZOOM = 6

/**
 * The map canvas. Camera and drawing live outside React state: React only renders the canvas
 * and the buttons, and a frame is drawn only when something changed and the tab is visible.
 */
export function MapView({
  scene,
  ref,
  onFrame,
  onSelect,
  onHover,
  bare = false,
  transparent = false,
  onFullscreen,
}: Props) {
  const { t } = useTranslation()
  const canvas = useRef<HTMLCanvasElement>(null)
  const sceneRef = useRef(scene)
  const camera = useRef<Camera | null>(null)
  const viewport = useRef<Viewport>({ width: 0, height: 0 })
  const request = useRef(0)
  const frameHook = useRef(onFrame)
  const hoverHook = useRef(onHover)
  const pointer = useRef<{ x: number; y: number } | null>(null)
  const hovered = useRef('')
  /** The least zoom to follow the selected player with; null once the map was moved by hand. */
  const following = useRef<number | null>(null)
  const draw = useRef<() => void>(() => undefined)

  function invalidate() {
    if (request.current === 0) request.current = requestAnimationFrame(() => draw.current())
  }

  function update(change: (current: Camera, size: Viewport) => Camera) {
    if (camera.current === null) return
    camera.current = change(camera.current, viewport.current)
    invalidate()
  }

  function zoomBy(
    factor: number,
    sx = viewport.current.width / 2,
    sy = viewport.current.height / 2,
  ) {
    update((current, size) => zoomAt(current, size, sx, sy, factor))
  }

  function recenter() {
    following.current = null
    update((_, size) => centeredCamera(size))
  }

  function follow() {
    following.current = FOLLOW_ZOOM
    invalidate()
  }

  function view(): Viewpoint | null {
    if (camera.current === null || fitScale(viewport.current) === 0) return null
    const { x, y } = camera.current
    const zoom = zoomLevel(camera.current, viewport.current)
    return { x, y, zoom, following: following.current !== null }
  }

  useImperativeHandle(ref, () => ({ invalidate, center: recenter, follow, view }))

  function keepSelectedInView() {
    if (following.current === null || camera.current === null) return
    const { markers, selected } = sceneRef.current
    const target = markers.find((marker) => marker.id === selected)
    if (!target) return
    camera.current = centerOn(
      camera.current,
      viewport.current,
      target.x,
      target.y,
      following.current,
    )
    // Only the first step zooms in, after that the zoom is up to the viewer.
    following.current = 0
  }

  function playersUnder(x: number, y: number): string[] {
    if (camera.current === null) return []
    const { markers, vehicles, visible } = sceneRef.current
    const under = <T extends { x: number; y: number }>(things: readonly T[]) =>
      nearestTo(things, camera.current!, viewport.current, x, y, HOVER_REACH)
    const vehicle = visible.vehicles ? under(vehicles) : null
    if (vehicle) return vehicle.crew
    const marker = visible.players ? under(markers) : null
    return marker ? [marker.id] : []
  }

  /** Players move under a still pointer too, so this runs after each frame as well. */
  function updateHover() {
    const at = pointer.current
    const ids = at ? playersUnder(at.x, at.y) : []
    const key = at && ids.length > 0 ? [at.x, at.y, ...ids].join() : ''
    if (key === hovered.current) return
    hovered.current = key
    hoverHook.current?.(at && key ? { ids, ...at, ...viewport.current } : null)
  }

  const hoverAfterFrame = useEffectEvent(updateHover)

  useEffect(() => {
    frameHook.current = onFrame
    hoverHook.current = onHover
  }, [onFrame, onHover])

  useEffect(() => {
    if (scene.selected !== sceneRef.current.selected)
      following.current = scene.selected === null ? null : FOLLOW_ZOOM
    sceneRef.current = scene
    invalidate()
  }, [scene])

  useEffect(() => {
    const element = canvas.current
    const context = element?.getContext('2d')
    if (!element || !context) return

    draw.current = () => {
      request.current = 0
      if (document.hidden || camera.current === null) return
      const started = performance.now()
      keepSelectedInView()
      const ratio = window.devicePixelRatio || 1
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      drawMap(context as Ctx, viewport.current, camera.current, sceneRef.current)
      frameHook.current?.(performance.now() - started)
      hoverAfterFrame()
    }

    function resize() {
      const size = { width: element!.clientWidth, height: element!.clientHeight }
      const ratio = window.devicePixelRatio || 1
      element!.width = Math.max(1, Math.round(size.width * ratio))
      element!.height = Math.max(1, Math.round(size.height * ratio))
      const first = camera.current === null
      viewport.current = size
      camera.current = first ? centeredCamera(size) : limit(camera.current!, size)
      invalidate()
    }

    const observer = new ResizeObserver(resize)
    observer.observe(element)
    const visible = () => invalidate()
    document.addEventListener('visibilitychange', visible)
    resize()
    return () => {
      observer.disconnect()
      document.removeEventListener('visibilitychange', visible)
      cancelAnimationFrame(request.current)
      request.current = 0
      draw.current = () => undefined
    }
  }, [])

  const drag = useRef<{ x: number; y: number; startX: number; startY: number } | null>(null)

  function click(event: React.PointerEvent<HTMLCanvasElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    if (camera.current === null) return
    const found = nearestTo(
      sceneRef.current.markers,
      camera.current,
      viewport.current,
      event.clientX - box.left,
      event.clientY - box.top,
      CLICK_REACH,
    )
    if (found) {
      update((current, size) => centerOn(current, size, found.x, found.y, FOLLOW_ZOOM))
      if (found.id === sceneRef.current.selected) following.current = FOLLOW_ZOOM
    }
    onSelect?.(found?.id ?? null)
  }

  return (
    <div
      className={`relative h-full w-full overflow-hidden ${
        transparent ? '' : 'rounded border border-line bg-panel'
      }`}
    >
      <canvas
        ref={canvas}
        className="block h-full w-full cursor-grab touch-none active:cursor-grabbing"
        onWheel={(event) => {
          const box = event.currentTarget.getBoundingClientRect()
          zoomBy(
            Math.exp(-event.deltaY * WHEEL_STEP),
            event.clientX - box.left,
            event.clientY - box.top,
          )
        }}
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId)
          pointer.current = null
          updateHover()
          drag.current = {
            x: event.clientX,
            y: event.clientY,
            startX: event.clientX,
            startY: event.clientY,
          }
        }}
        onPointerMove={(event) => {
          const from = drag.current
          if (!from) {
            const box = event.currentTarget.getBoundingClientRect()
            pointer.current = { x: event.clientX - box.left, y: event.clientY - box.top }
            updateHover()
            return
          }
          drag.current = { ...from, x: event.clientX, y: event.clientY }
          if (Math.hypot(event.clientX - from.startX, event.clientY - from.startY) > CLICK_DRIFT)
            following.current = null
          update((current, size) =>
            panBy(current, size, event.clientX - from.x, event.clientY - from.y),
          )
        }}
        onPointerUp={(event) => {
          const from = drag.current
          drag.current = null
          if (
            from &&
            Math.hypot(event.clientX - from.startX, event.clientY - from.startY) <= CLICK_DRIFT
          )
            click(event)
        }}
        onPointerCancel={() => (drag.current = null)}
        onPointerLeave={() => {
          pointer.current = null
          updateHover()
        }}
        onDoubleClick={recenter}
      />
      <div className={bare ? 'hidden' : 'absolute right-3 top-3 flex flex-col gap-1'}>
        <MapButton label={t('map.zoomIn')} onClick={() => zoomBy(BUTTON_STEP)}>
          +
        </MapButton>
        <MapButton label={t('map.zoomOut')} onClick={() => zoomBy(1 / BUTTON_STEP)}>
          −
        </MapButton>
        <MapButton label={t('map.center')} onClick={recenter}>
          ◎
        </MapButton>
        {onFullscreen && (
          <MapButton label={t('map.fullscreen')} onClick={onFullscreen}>
            ⛶
          </MapButton>
        )}
      </div>
    </div>
  )
}

function MapButton(props: { label: string; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-label={props.label}
      title={props.label}
      onClick={props.onClick}
      className="size-8 rounded border border-line bg-ink/80 text-lg leading-none hover:border-accent"
    >
      {props.children}
    </button>
  )
}
