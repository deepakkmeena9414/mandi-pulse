import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
import { validateRegionManifest } from '../lib/region-manifest'

const asset = {
  art: 'regions/art/mp-0123456789.svg',
  photo: 'regions/photo/mp-abcdef0123.jpg',
  photoSmall: { path: 'regions/photo/mp-1234567890.jpg', width: 640, height: 429 },
  width: 1280,
  height: 857,
  credit: 'Fixture artist',
  licence: { name: 'CC BY 4.0', url: 'https://creativecommons.org/licenses/by/4.0/' },
  source: 'https://commons.wikimedia.org/wiki/File:Fixture.jpg',
  title: 'Fixture.jpg',
  place: { en: 'Fixture lake', hi: 'नमूना झील' },
}

it('accepts all 36 published entries and preserves their credits', () => {
  const value = JSON.parse(readFileSync(new URL('../../public/regions/manifest.json', import.meta.url), 'utf8'))
  expect(Object.keys(value)).toHaveLength(36)
  expect(Object.values(value).every((entry) => (entry as typeof asset).photoSmall?.width === 640)).toBe(true)
  expect(validateRegionManifest(value)).toEqual(value)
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
