import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import './i18n'
import './index.css'
import { streamUrl } from './live/stream'
import { KillOverlay } from './overlay/KillOverlay'
import { MapOverlay } from './overlay/MapOverlay'
import { killOptions, mapOptions, overlayKind } from './overlay/options'

// An overlay keeps the token in its address: OBS reloads the page from there.
const kind = overlayKind(location.search)
const stream = kind && streamUrl(location)

function page() {
  if (!stream) return <App />
  if (kind === 'map') return <MapOverlay url={stream} options={mapOptions(location.search)} />
  return <KillOverlay url={stream} options={killOptions(location.search)} />
}

createRoot(document.getElementById('root')!).render(<StrictMode>{page()}</StrictMode>)
