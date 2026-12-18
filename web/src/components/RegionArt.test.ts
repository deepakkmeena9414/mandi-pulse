import { expect, it } from 'vitest'
import { validateRegionManifest } from '../lib/region-manifest'
import { photoFixture as asset, published } from '../../fixtures/regional'

it('accepts all 36 published entries and preserves their credits', () => {
  expect(Object.keys(published)).toHaveLength(36)
  const validated = validateRegionManifest(published)
  expect(validated).toEqual(published)
  for (const entry of Object.values(validated!)) {
    if (entry.photo) expect(entry.photoSmall?.width).toBe(640)
  }
})

it('accepts a state whose photo was removed', () => {
  const entry = { art: asset.art, place: asset.place }
  expect(validateRegionManifest({ mp: entry })).toEqual({ mp: entry })
})

it('accepts a previously published single-size image and its credit', () => {
  const { photoSmall, ...legacy } = asset
  expect(photoSmall.width).toBe(640)
  expect(validateRegionManifest({ mp: legacy })).toEqual({ mp: legacy })
})

it('rejects an orphan compact variant', () => {
  const { art, place, photoSmall } = asset
  expect(validateRegionManifest({ mp: { art, place, photoSmall } })).toBeNull()
})

it.each([
  { art: 'regions/art/../mp-0123456789.svg' },
  { art: 'regions/art/ka-0123456789.svg' },
  { art: 'regions/art/mp.svg' },
  { art: 'https://example.org/field.svg' },
  { photo: 'regions/photo/mp.svg' },
  { photo: 'regions/photo/mp.jpg' },
  { photo: 'regions/photo/mp-ghijkl0123.jpg' },
  { photo: 'regions/photo/mp-abcdef0123.jpg?redirect=true' },
  { photoSmall: null },
  { photoSmall: { width: 640, height: 429 } },
  { photoSmall: { ...asset.photoSmall, path: asset.photo } },
  { photoSmall: { ...asset.photoSmall, path: 'regions/photo/ka-1234567890.jpg' } },
  { photoSmall: { ...asset.photoSmall, width: 1280 } },
  { photoSmall: { ...asset.photoSmall, height: 426 } },
  { source: 'http://commons.wikimedia.org/wiki/File:Fixture.jpg' },
  { source: 'javascript:alert(1)' },
  { credit: '' },
  { title: '' },
  { place: { en: 'Fixture lake' } },
  { place: { en: 'Fixture lake', hi: '' } },
  { licence: null },
  { licence: { ...asset.licence, name: 'CC BY-NC 4.0' } },
  { licence: { ...asset.licence, name: 'CC BY-ND 4.0' } },
  { licence: { ...asset.licence, url: 'http://creativecommons.org/licenses/by/4.0/' } },
  { width: 0 },
  { height: 1.5 },
])('rejects invalid regional art %j', (patch) => {
  expect(validateRegionManifest({ mp: { ...asset, ...patch } })).toBeNull()
})

it.each(['CC0 1.0', 'Public domain', 'CC BY 2.5', 'CC BY-SA 3.0'])('accepts the %s licence family', (name) => {
  expect(validateRegionManifest({ mp: { ...asset, licence: { ...asset.licence, name } } })).not.toBeNull()
})
