import { maps } from '../catalog'
import { mapImageUrl } from './useMapImage'

const pictures = Object.keys(import.meta.glob('../../public/maps/*.webp'))

describe('map pictures', () => {
  it('has one for every map of the catalog', () => {
    const bare = maps.filter((map) => !pictures.includes(`../../public${mapImageUrl(map)}`))
    expect(bare.map((map) => map.id)).toEqual([])
  })
})
