import { type RefObject, useRef, useState } from 'react'
import { type Hover, type MapHandle, MapView } from '../map/MapView'
import type { Display } from '../map/display'
import type { Scene } from '../map/scene'
import { MatchBar } from '../panels/MatchBar'
import { PlayerCard, PlayerTooltip } from '../panels/PlayerCard'
import { PlayerSearch } from '../panels/PlayerSearch'
import type { Frame } from '../recording'
import { DisplaySettings } from './DisplaySettings'

const TOOLTIP_GAP = 16

interface Props {
  scene: Scene
  frame: Frame | null
  onSelect: (id: string | null) => void
  display: Display
  onDisplay: (display: Display) => void
  /** Only the map, with nothing over it but the tooltip. */
  bare?: boolean
  onFullscreen?: () => void
  /** Filled in with the map, for whoever needs its camera. */
  handle?: RefObject<MapHandle | null>
}

/** The map of a match with everything that lies over it: layers, score, search and players. */
export function MatchMap({
  scene,
  frame,
  onSelect,
  display,
  onDisplay,
  bare = false,
  onFullscreen,
  handle,
}: Props) {
  const own = useRef<MapHandle>(null)
  const map = handle ?? own
  const [hover, setHover] = useState<Hover | null>(null)
  const players = frame?.players ?? []
  const selected = players.find((player) => player.id === scene.selected)
  const hovered = players.filter((player) => hover?.ids.includes(player.id))

  return (
    <div className="relative min-w-0 flex-1 overflow-hidden">
      <MapView
        ref={map}
        scene={scene}
        onSelect={onSelect}
        onHover={setHover}
        bare={bare}
        onFullscreen={onFullscreen}
      />
      {!bare && (
        <>
          <DisplaySettings display={display} onChange={onDisplay} />
          {frame && <MatchBar session={frame.session} />}
          <PlayerSearch
            players={players}
            onPick={(id) => {
              onSelect(id)
              map.current?.follow()
            }}
          />
        </>
      )}
      {!bare && selected && (
        <PlayerCard
          player={selected}
          onFollow={() => map.current?.follow()}
          onClose={() => onSelect(null)}
        />
      )}
      {hover && hovered.length > 0 && (
        <div
          role="tooltip"
          style={tooltipPlace(hover)}
          className="pointer-events-none absolute z-10 rounded border border-line bg-ink/90 p-3 text-sm"
        >
          <PlayerTooltip players={hovered} />
        </div>
      )}
    </div>
  )
}

/** Beside the pointer, on the side where there is more room. */
function tooltipPlace({ x, y, width, height }: Hover) {
  return {
    ...(x < width / 2 ? { left: x + TOOLTIP_GAP } : { right: width - x + TOOLTIP_GAP }),
    ...(y < height / 2 ? { top: y + TOOLTIP_GAP } : { bottom: height - y + TOOLTIP_GAP }),
  }
}
