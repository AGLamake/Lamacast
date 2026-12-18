import type { Spawn } from '../analysis/spawns'
import type { Territory } from '../analysis/territory'
import type { Vehicle } from '../analysis/vehicles'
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

/** Which things the map draws; each can be switched off. */
export interface Visible {
  territory: boolean
  points: boolean
  players: boolean
  garrisons: boolean
  outposts: boolean
  vehicles: boolean
}

export const ALL_VISIBLE: Visible = {
  territory: true,
  points: true,
  players: true,
  garrisons: true,
  outposts: true,
  vehicles: true,
}

/** What the map shows. The renderer only reads it. */
export interface Scene {
  layer: Layer | null
  orientation: 'horizontal' | 'vertical'
  /** The tactical map picture, if it is loaded. */
  image: CanvasImageSource | null
  /** Who holds each row of the map; null when there is no session to tell. */
  territory: Territory | null
  markers: readonly Marker[]
  spawns: readonly Spawn[]
  vehicles: readonly Vehicle[]
  visible: Visible
  /** Role icons for the markers; plain discs are drawn without them. */
  icons: Icons | null
  /** The marker that was clicked: it gets a ring and a label. */
  selected: string | null
}

export const EMPTY_SCENE: Scene = {
  layer: null,
  orientation: 'horizontal',
  image: null,
  territory: null,
  markers: [],
  spawns: [],
  vehicles: [],
  visible: ALL_VISIBLE,
  icons: null,
  selected: null,
}
