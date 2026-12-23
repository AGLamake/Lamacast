import { type ActivePoints, UNKNOWN } from '../analysis/active'
import type { Spawn } from '../analysis/spawns'
import type { Territory } from '../analysis/territory'
import type { Vehicle } from '../analysis/vehicles'
import type { Layer } from '../catalog'
import type { Orientation } from './camera'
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

/** How long a death stays on the map, in milliseconds of watching. */
export const DEATH_MS = 1500

/** Someone who has just been killed. */
export interface FadingDeath {
  /** World centimetres. */
  x: number
  y: number
  side: Side
  /** Where the killer was, if that is known. */
  from: { x: number; y: number } | null
  /** Milliseconds it has been on the screen. */
  age: number
}

/** The colours of the two sides, as #rrggbb. */
export type Colors = Record<'allies' | 'axis', string>

export const SIDE_COLORS: Colors = { allies: '#4da3ff', axis: '#ff6a5c' }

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
  orientation: Orientation
  /** The tactical map picture, if it is loaded. */
  image: CanvasImageSource | null
  /** Who holds each row of the map; null when there is no session to tell. */
  territory: Territory | null
  /** The point in play in each row, where it is known. */
  activePoints: ActivePoints
  markers: readonly Marker[]
  spawns: readonly Spawn[]
  vehicles: readonly Vehicle[]
  deaths: readonly FadingDeath[]
  visible: Visible
  colors: Colors
  /** Role icons for the markers; plain discs are drawn without them. */
  icons: Icons | null
  /** The marker that was clicked: it gets a ring and a label. */
  selected: string | null
  /** The language of the names of the game: points and roles. */
  language: string
}

export const EMPTY_SCENE: Scene = {
  layer: null,
  orientation: 'horizontal',
  image: null,
  territory: null,
  activePoints: UNKNOWN,
  markers: [],
  spawns: [],
  vehicles: [],
  deaths: [],
  visible: ALL_VISIBLE,
  colors: SIDE_COLORS,
  icons: null,
  selected: null,
  language: 'en',
}
