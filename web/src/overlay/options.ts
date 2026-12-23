import { LANGUAGES, type Language } from '../i18n'
import { ALL_VISIBLE, type Colors, SIDE_COLORS, type Visible } from '../map/scene'

/** How a kill feed overlay looks; every part of it is a parameter of the link. */
export interface KillOptions {
  /** How many kills are shown at most. */
  lines: number
  /** How long a kill stays, 0 for as long as there is room. */
  seconds: number
  /** Height of the text in pixels. */
  size: number
  align: 'left' | 'right'
  weapon: 'icon' | 'name' | 'both'
  /** Darkness of the plate under a line, in percent. */
  plate: number
  allies: string
  axis: string
  lang: Language | null
}

function number(params: URLSearchParams, name: string, usual: number, low: number, high: number) {
  const value = Number(params.get(name) || NaN)
  return Number.isFinite(value) ? Math.min(Math.max(value, low), high) : usual
}

function choice<T extends string>(params: URLSearchParams, name: string, known: readonly T[]) {
  return known.find((value) => value === params.get(name)) ?? null
}

/** A colour without its #, which would end the query of the link. */
function color(params: URLSearchParams, name: 'allies' | 'axis'): string {
  const value = params.get(name) ?? ''
  return /^[0-9a-f]{6}$/i.test(value) ? `#${value}` : SIDE_COLORS[name]
}

/** The options in a link; what is missing or makes no sense keeps its usual value. */
export function killOptions(search: string): KillOptions {
  const params = new URLSearchParams(search)
  return {
    lines: Math.round(number(params, 'lines', 6, 1, 30)),
    seconds: number(params, 'seconds', 10, 0, 600),
    size: number(params, 'size', 20, 8, 100),
    align: choice(params, 'align', ['left', 'right']) ?? 'right',
    weapon: choice(params, 'weapon', ['icon', 'name', 'both']) ?? 'icon',
    plate: number(params, 'plate', 60, 0, 100),
    allies: color(params, 'allies'),
    axis: color(params, 'axis'),
    lang: choice(params, 'lang', LANGUAGES),
  }
}

/** The options that differ from the usual ones; the language is always told, OBS has its own. */
function differing(chosen: object, usual: object): URLSearchParams {
  const query = new URLSearchParams()
  for (const [name, value] of Object.entries(chosen)) {
    if (value === null || value === (usual as Record<string, unknown>)[name]) continue
    query.set(name, String(value).replace(/^#/, ''))
  }
  return query
}

/** The other way round from `killOptions`. */
export function killQuery(options: KillOptions): URLSearchParams {
  return differing(options, killOptions(''))
}

/** How a minimap overlay looks. Its size is that of the browser source. */
export interface MapOptions {
  visible: Visible
  colors: Colors
  /** How solid the whole map is, in percent. */
  opacity: number
  lang: Language | null
}

/** Everything but the layers named in `hide=`, separated by commas. */
function shownLayers(params: URLSearchParams): Visible {
  const hidden = (params.get('hide') ?? '').split(',')
  const layers = Object.keys(ALL_VISIBLE).map((layer) => [layer, !hidden.includes(layer)])
  return Object.fromEntries(layers) as unknown as Visible
}

export function mapOptions(search: string): MapOptions {
  const params = new URLSearchParams(search)
  return {
    visible: shownLayers(params),
    colors: { allies: color(params, 'allies'), axis: color(params, 'axis') },
    opacity: number(params, 'opacity', 100, 10, 100),
    lang: choice(params, 'lang', LANGUAGES),
  }
}

/** The other way round from `mapOptions`. */
export function mapQuery({ visible, colors, opacity, lang }: MapOptions): URLSearchParams {
  const hidden = Object.entries(visible).flatMap(([layer, shown]) => (shown ? [] : [layer]))
  const usual = { hide: '', opacity: 100, ...SIDE_COLORS }
  return differing({ hide: hidden.join(), opacity, ...colors, lang }, usual)
}

export type OverlayKind = 'kills' | 'map'

/** Which overlay the page was opened as, if any. */
export function overlayKind(search: string): OverlayKind | null {
  const kind = new URLSearchParams(search).get('overlay')
  return kind === 'kills' || kind === 'map' ? kind : null
}
