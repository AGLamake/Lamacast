import { LANGUAGES, type Language } from '../i18n'
import { SIDE_COLORS } from '../map/scene'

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

/** Which overlay the page was opened as, if any. */
export function overlayKind(search: string): 'kills' | null {
  return new URLSearchParams(search).get('overlay') === 'kills' ? 'kills' : null
}
