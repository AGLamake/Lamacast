import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import './i18n'
import './index.css'
import { streamUrl } from './live/stream'
import { KillOverlay } from './overlay/KillOverlay'
import { MapOverlay } from './overlay/MapOverlay'
import { killOptions, mapOptions, overlayKind } from './overlay/options'
import { sampleSocket } from './overlay/sample'

// An overlay keeps the token in its address: OBS reloads the page from there.
const kind = overlayKind(location.search)
// The setup screen previews an overlay with a made up match instead of a stream.
const sample = new URLSearchParams(location.search).has('sample')
const stream = kind && (sample ? new URL('ws://sample.invalid') : streamUrl(location))
const open = sample ? sampleSocket : undefined

function page() {
  if (!stream) return <App />
  if (kind === 'map')
    return <MapOverlay url={stream} options={mapOptions(location.search)} open={open} />
  return <KillOverlay url={stream} options={killOptions(location.search)} open={open} />
}

createRoot(document.getElementById('root')!).render(<StrictMode>{page()}</StrictMode>)
