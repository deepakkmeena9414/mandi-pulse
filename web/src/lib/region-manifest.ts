import { useEffect, useState } from 'react'
import type { Names } from './contracts'

interface PhotoCredit {
  photo: string
  width: number
  height: number
  photoSmall?: { path: string; width: number; height: number }
  title: string
  credit: string
  attribution?: string
  licence: { name: string; url: string }
  source: string
}

export type RegionAsset = { art: string; place: Names } & (PhotoCredit | { photo?: undefined })
export type RegionManifest = Readonly<Record<string, RegionAsset>>

const stateKey = /^[a-z0-9]+(?:-[a-z0-9]+)*$/
const licenceName = /^(?:Public Domain|(?:CC0|CC BY(?:-SA)?)(?: (?:[1-4]\.0|2\.5))?(?: (?:International|Unported|Universal))?)$/i
const base = import.meta.env.BASE_URL

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function label(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0 && value.length <= 1024
}

function dimension(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value > 0 && value <= 16384
}

function https(value: unknown): value is string {
  if (typeof value !== 'string' || !value.startsWith('https://')) return false
  try {
    const url = new URL(value)
    return Boolean(url.hostname && !url.username && !url.password)
  } catch { return false }
}

function assetPath(value: unknown, prefix: string, extension: string): value is string {
  return typeof value === 'string' && value.length === prefix.length + 10 + extension.length
    && value.startsWith(prefix) && value.endsWith(extension)
    && /^[a-f0-9]{10}$/.test(value.slice(prefix.length, -extension.length))
}

export function validateRegionManifest(value: unknown): RegionManifest | null {
  if (!record(value)) return null
  const result: Record<string, RegionAsset> = Object.create(null)
  for (const [id, entry] of Object.entries(value)) {
    if (!stateKey.test(id) || !record(entry)) return null
    const { art, place, photo, photoSmall, width, height, title, credit, attribution, licence, source } = entry
    if (!assetPath(art, `regions/art/${id}-`, '.svg') || !record(place) || !label(place.en) || !label(place.hi)) return null
    const names = { en: place.en, hi: place.hi }
    if (photo === undefined && Object.keys(entry).length === 2) {
      result[id] = { art, place: names }
      continue
    }
    if (!assetPath(photo, `regions/photo/${id}-`, '.jpg') || !dimension(width) || !dimension(height)
      || !label(title) || !label(credit) || (attribution !== undefined && !label(attribution)) || !https(source)
      || !record(licence) || !label(licence.name) || !licenceName.test(licence.name) || !https(licence.url)) return null
    const asset: RegionAsset = { art, place: names, photo, width, height, title, credit, attribution, licence: { name: licence.name, url: licence.url }, source }
    // Older archived shells published a single size.
    if (Object.hasOwn(entry, 'photoSmall')) {
      if (!record(photoSmall) || !assetPath(photoSmall.path, `regions/photo/${id}-`, '.jpg')
        || photoSmall.path === photo || width !== 1280 || photoSmall.width !== 640
        || !dimension(photoSmall.height) || Math.abs(photoSmall.height * 2 - height) > 1) return null
      asset.photoSmall = { path: photoSmall.path, width: photoSmall.width, height: photoSmall.height }
    }
    result[id] = asset
  }
  return result
}

let manifest: Promise<RegionManifest | null> | undefined

async function loadManifest() {
  try {
    const response = await fetch(`${base}regions/manifest.json`, { mode: 'same-origin', redirect: 'error' })
    return response.ok ? validateRegionManifest(await response.json()) : null
  } catch { return null }
}

export function useRegionManifest(enabled = true) {
  const [data, setData] = useState<RegionManifest | null>(null)
  useEffect(() => {
    if (!enabled) return undefined
    let active = true
    manifest ??= loadManifest().then((result) => {
      if (!result) manifest = undefined
      return result
    })
    void manifest.then((result) => { if (active) setData(result) })
    return () => { active = false }
  }, [enabled])
  return data
}
