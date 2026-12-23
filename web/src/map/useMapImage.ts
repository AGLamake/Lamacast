import { useEffect, useState } from 'react'
import type { MapInfo } from '../catalog'

/** Where the tactical picture of a map is served from. */
export function mapImageUrl(map: MapInfo): string {
  return `${import.meta.env.BASE_URL}maps/${map.short_name.toLowerCase()}.webp`
}

/** The picture of a map for drawing outside React; null when there is none. */
export async function loadMapImage(map: MapInfo): Promise<HTMLImageElement | null> {
  const image = new Image()
  image.src = mapImageUrl(map)
  try {
    await image.decode()
    return image
  } catch {
    return null
  }
}

/** The picture of a map once it has loaded; null while loading and when there is none. */
export function useMapImage(map: MapInfo | undefined): HTMLImageElement | null {
  const [loaded, setLoaded] = useState<{ url: string; image: HTMLImageElement } | null>(null)
  const url = map ? mapImageUrl(map) : null

  useEffect(() => {
    if (!url) return
    const image = new Image()
    image.onload = () => setLoaded({ url, image })
    image.src = url
    return () => {
      image.onload = null
    }
  }, [url])

  return loaded && loaded.url === url ? loaded.image : null
}
