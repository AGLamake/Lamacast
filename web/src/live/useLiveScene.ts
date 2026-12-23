import { useMemo } from 'react'
import { findLayer, findMap } from '../catalog'
import { fadingAt } from '../file/deaths'
import { type Look, sceneBetween } from '../file/view'
import { useIcons } from '../map/useIcons'
import { useMapImage } from '../map/useMapImage'
import { shownTime, type StreamState } from './stream'
import { useNow } from './useStream'

type Choices = Pick<Look, 'selected' | 'language' | 'visible' | 'colors'>

/** The map of a stream as it is this very frame, and the moment of the match it shows. */
export function useLiveScene(state: StreamState, choices: Choices) {
  const { selected, language, visible, colors } = choices
  const { before, latest } = state
  const now = useNow(state.status === 'streaming')
  const icons = useIcons()
  const frames = useMemo(
    () => (before && latest ? { before, after: latest } : null),
    [before, latest],
  )
  const streaming = state.status === 'streaming'
  const time = streaming ? shownTime(state, now) : (latest?.t ?? 0)
  const map = latest ? findMap(findLayer(latest.session.map)?.map ?? '') : undefined
  const image = useMapImage(map)
  const scene = useMemo(
    () =>
      sceneBetween(frames, time, {
        image,
        icons,
        selected,
        language,
        visible,
        colors,
        spawns: state.spawns,
        activePoints: state.activePoints,
        // Time stands still once the stream is over, and nothing would fade any more.
        deaths: streaming ? fadingAt(state.deaths, time) : [],
      }),
    [
      frames,
      time,
      streaming,
      image,
      icons,
      selected,
      language,
      visible,
      colors,
      state.spawns,
      state.activePoints,
      state.deaths,
    ],
  )
  return { scene, time }
}
