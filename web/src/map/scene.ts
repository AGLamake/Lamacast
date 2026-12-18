import type { Layer } from '../catalog'

export type Side = 'allies' | 'axis' | 'none'

/** A player on the map. */
export interface Marker {
  id: string
  /** World centimetres. */
  x: number
  y: number
  side: Side
}

/** What the map shows. The renderer only reads it. */
export interface Scene {
  layer: Layer | null
  orientation: 'horizontal' | 'vertical'
  /** The tactical map picture, if it is loaded. */
  image: CanvasImageSource | null
  markers: readonly Marker[]
}

export const EMPTY_SCENE: Scene = {
  layer: null,
  orientation: 'horizontal',
  image: null,
  markers: [],
}
