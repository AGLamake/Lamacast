import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import './i18n'
import './index.css'
import { streamUrl } from './live/stream'
import { KillOverlay } from './overlay/KillOverlay'
import { killOptions, overlayKind } from './overlay/options'

// An overlay keeps the token in its address: OBS reloads the page from there.
const stream = overlayKind(location.search) && streamUrl(location)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {stream ? <KillOverlay url={stream} options={killOptions(location.search)} /> : <App />}
  </StrictMode>,
)
