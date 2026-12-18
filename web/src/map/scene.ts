import type { Layer } from '../catalog'
import type { Icons } from './icons'

export type Side = 'allies' | 'axis' | 'none'

/** A player on the map. */
export interface Marker {
  id: string
  /** World centimetres. */
  x: number
  y: number
  side: Side
  name: string
  role: string
  unit: string
}

/** What the map shows. The renderer only reads it. */
export interface Scene {
  layer: Layer | null
  orientation: 'horizontal' | 'vertical'
  /** The tactical map picture, if it is loaded. */
  image: CanvasImageSource | null
  markers: readonly Marker[]
  /** Role icons for the markers; plain discs are drawn without them. */
  icons: Icons | null
  /** The marker that was clicked: it gets a ring and a label. */
  selected: string | null
}

export const EMPTY_SCENE: Scene = {
  layer: null,
  orientation: 'horizontal',
  image: null,
  markers: [],
  icons: null,
  selected: null,
}
