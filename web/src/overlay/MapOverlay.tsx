import { useTranslation } from 'react-i18next'
import type { StreamState } from '../live/stream'
import { useLiveScene } from '../live/useLiveScene'
import type { OpenSocket } from '../live/useStream'
import { MapView } from '../map/MapView'
import type { MapOptions } from './options'
import { useOverlayStream } from './useOverlayStream'

interface Props {
  url: URL
  options: MapOptions
  open?: OpenSocket
}

/**
 * The rule against ghosting: a live stream with both teams as they are now is never drawn, as
 * whoever watches the broadcast would see it too. The server cuts the streams it may draw.
 */
function givesAway({ source, view }: StreamState): boolean {
  return source === 'live' && view === 'admin'
}

/** The map alone on a transparent page, for a browser source in OBS. */
export function MapOverlay({ url, options, open }: Props) {
  const { t, i18n } = useTranslation()
  const state = useOverlayStream(url, options.lang, open)
  const { visible, colors, opacity } = options
  const { scene } = useLiveScene(state, {
    selected: null,
    language: i18n.language,
    visible,
    colors,
  })

  if (givesAway(state))
    return (
      <p role="alert" className="m-2 inline-block rounded bg-ink/90 p-3 text-amber-400">
        {t('overlay.fullStream')}
      </p>
    )
  if (!state.latest) return null
  return (
    <div className="h-screen" style={{ opacity: opacity / 100 }}>
      <MapView scene={scene} bare transparent />
    </div>
  )
}
