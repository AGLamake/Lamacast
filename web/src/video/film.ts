import { type ActiveTimeline } from '../analysis/active'
import type { SpawnTimeline } from '../analysis/spawns'
import { findLayer, findMap, type MapInfo } from '../catalog'
import { factionName } from '../catalog/names'
import { type Death, fadingAt } from '../file/deaths'
import { type Surrounding, covers, surrounding } from '../file/surrounding'
import { sceneBetween } from '../file/view'
import i18n from '../i18n'
import { type Camera, type Viewport, centerOn, fitScale, limit } from '../map/camera'
import type { Display } from '../map/display'
import type { Icons } from '../map/icons'
import type { Viewpoint } from '../map/MapView'
import { type Ctx, drawMap } from '../map/renderer'
import type { Scene } from '../map/scene'
import { loadMapImage } from '../map/useMapImage'
import { clock } from '../panels/clock'
import { scoreOf } from '../panels/score'
import type { RecordingReader, SessionRow } from '../recording'
import type { Segment } from './segment'

/** Films are laid out on this screen and enlarged, so signs look the same in every size. */
export const SCREEN: Viewport = { width: 1280, height: 720 }

const WHOLE_MAP: Viewpoint = { x: 0, y: 0, zoom: 1, following: false }

/** A recording with the look of its map at the moment the export starts; the film keeps that look. */
export interface Shot {
  reader: RecordingReader
  view: Viewpoint | null
  display: Display
  selected: string | null
  language: string
  icons: Icons
  spawns: SpawnTimeline
  active: ActiveTimeline
  deaths: readonly Death[]
}

export type FilmCtx = Ctx & { globalCompositeOperation: GlobalCompositeOperation }

/** Gives the function that draws the match at a moment; the moments have to go forward. */
export function startFilm(shot: Shot, { from, speed }: Segment) {
  const { reader, display, selected, language, icons } = shot
  const view = shot.view ?? WHOLE_MAP
  let camera = limit({ x: view.x, y: view.y, scale: fitScale(SCREEN) * view.zoom }, SCREEN)
  let frames: Surrounding | null = null
  let picture: { map: MapInfo; image: HTMLImageElement | null } | null = null

  async function imageFor(session: SessionRow | undefined) {
    const map = findMap(findLayer(session?.map ?? '')?.map ?? '')
    if (!map) return null
    if (picture?.map !== map) picture = { map, image: await loadMapImage(map) }
    return picture.image
  }

  return async (ctx: FilmCtx, time: number): Promise<void> => {
    if (!frames || !covers(frames, time)) frames = await surrounding(reader, time)
    const session = frames?.before.session
    const scene = sceneBetween(frames, time, {
      image: await imageFor(session),
      icons,
      selected,
      language,
      spawns: shot.spawns.at(time),
      activePoints: shot.active.at(time),
      deaths: fadingAt(shot.deaths, time, from, speed),
      ...display,
    })
    if (view.following) camera = followSelected(camera, scene)
    drawMap(ctx, SCREEN, camera, scene)
    drawBackground(ctx)
    if (session) drawScore(ctx, session, scene, time)
  }
}

function followSelected(camera: Camera, { markers, selected }: Scene): Camera {
  const target = markers.find((marker) => marker.id === selected)
  return target ? centerOn(camera, SCREEN, target.x, target.y, 0) : camera
}

/** A video has no transparency: what the map left clear would come out black. */
function drawBackground(ctx: FilmCtx): void {
  ctx.save()
  ctx.globalCompositeOperation = 'destination-over'
  ctx.fillStyle = '#1b212a'
  ctx.fillRect(0, 0, SCREEN.width, SCREEN.height)
  ctx.restore()
}

const BAR = { width: 400, height: 40, top: 12 }
const TIME_LEFT_ROOM = 16
const SCORE_ROOM = 56

/** The score with the time left, as over the map in the viewer, and the time of the recording. */
function drawScore(ctx: FilmCtx, session: SessionRow, { colors, language }: Scene, time: number) {
  const { allies, axis, alliedFaction, axisFaction } = scoreOf(session)
  const t = i18n.getFixedT(language)
  const name = (faction: string | undefined, side: 'allies' | 'axis') =>
    faction ? factionName(faction, language) : t(`board.${side}`)
  const middle = SCREEN.width / 2
  const line = BAR.top + 20

  ctx.save()
  ctx.fillStyle = 'rgba(18,22,28,0.8)'
  const height = BAR.height + (session.remaining_time > 0 ? TIME_LEFT_ROOM : 0)
  ctx.fillRect(middle - BAR.width / 2, BAR.top, BAR.width, height)
  ctx.fillRect(12, SCREEN.height - 40, 84, 28)
  ctx.textBaseline = 'middle'

  ctx.font = '16px sans-serif'
  ctx.textAlign = 'right'
  ctx.fillStyle = colors.allies
  ctx.fillText(name(alliedFaction, 'allies'), middle - SCORE_ROOM, line)
  ctx.textAlign = 'left'
  ctx.fillStyle = colors.axis
  ctx.fillText(name(axisFaction, 'axis'), middle + SCORE_ROOM, line)

  ctx.textAlign = 'center'
  ctx.fillStyle = '#e2e8f0'
  ctx.fillText(clock(time), 54, SCREEN.height - 26)
  ctx.font = 'bold 20px sans-serif'
  ctx.fillText(`${allies} – ${axis}`, middle, line)
  if (session.remaining_time > 0) {
    ctx.font = '13px sans-serif'
    ctx.fillStyle = '#94a3b8'
    ctx.fillText(clock(session.remaining_time * 1000), middle, line + 22)
  }
  ctx.restore()
}
