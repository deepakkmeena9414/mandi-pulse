import { readFileSync } from 'node:fs'
import { URL as FileURL } from 'node:url'
import type { RegionManifest } from '../src/lib/region-manifest'

export const published: RegionManifest = JSON.parse(readFileSync(new FileURL('../public/regions/manifest.json', import.meta.url), 'utf8'))
export const mpPlace = published.mp!.place

export const photoFixture = {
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
