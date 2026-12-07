import { expect, it } from 'vitest'
import { validateRegionManifest } from './RegionArt'

const asset = {
  lineArt: 'regions/mp/furrows-v1.svg',
  photo: 'regions/mp/field-v1.webp',
  width: 1200,
  height: 800,
  credit: 'Fixture artist',
  licence: 'CC BY 4.0',
  sourceUrl: 'https://example.org/field',
}
it('accepts published state IDs, same-site assets and visible attribution', () => {
  expect(validateRegionManifest({ mp: asset })).toEqual({ mp: asset })
  expect(validateRegionManifest({ mp: { ...asset, photo: undefined } })?.mp?.photo).toBeUndefined()
})
it.each([
  { lineArt: 'regions/mp/../other.svg' },
  { lineArt: 'https://example.org/field.svg' },
  { photo: 'regions/mp/field.svg' },
  { photo: 'regions/mp/field.webp?redirect=true' },
  { sourceUrl: 'javascript:alert(1)' },
  { credit: '' },
  { licence: null },
  { width: 0 },
  { height: 1.5 },
])('rejects invalid optional art %j', (patch) => {
  expect(validateRegionManifest({ mp: { ...asset, ...patch } })).toBeNull()
})
