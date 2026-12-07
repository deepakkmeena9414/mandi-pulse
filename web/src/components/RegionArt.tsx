import { useEffect, useState } from 'react'

// Paths are relative to the app base (e.g. regions/rajasthan/fields-a1b2c3.svg).
export interface RegionAsset {
  lineArt: string
  photo?: string
  width: number
  height: number
  credit: string
  licence: string
  sourceUrl: string
}

export type RegionManifest = Readonly<Record<string, RegionAsset>>

const regionPath = /^regions\/(?:[a-z0-9_-]+\/)*[a-z0-9_-]+\./i
function assetPath(value: unknown, extension: RegExp): value is string {
  return typeof value === 'string' && regionPath.test(value)
    && /^[a-z0-9_./-]+$/i.test(value) && !value.includes('..') && extension.test(value)
}

function label(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0 && value.length <= 240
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

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

export function validateRegionManifest(value: unknown): RegionManifest | null {
  if (!record(value)) return null
  const entries = Object.entries(value)
  const result: Record<string, RegionAsset> = Object.create(null)
  for (const [stateId, entry] of entries) {
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(stateId) || !record(entry)) return null
    const { lineArt, photo, width, height, credit, licence, sourceUrl } = entry
    if (!assetPath(lineArt, /\.svg$/i) || (photo !== undefined && !assetPath(photo, /\.(avif|webp|jpe?g|png)$/i))
      || !dimension(width) || !dimension(height) || !label(credit) || !label(licence) || !https(sourceUrl)) return null
    result[stateId] = { lineArt, photo, width, height, credit, licence, sourceUrl }
  }
  return result
}

const base = import.meta.env.BASE_URL
let manifest: Promise<RegionManifest | null> | undefined
function regions() {
  return manifest ??= fetch(`${base}regions/manifest.json`, { mode: 'same-origin', redirect: 'error' })
    .then(async (response) => response.ok ? validateRegionManifest(await response.json()) : null)
    .catch(() => null)
    .then((result) => {
      if (!result) manifest = undefined
      return result
    })
}

/** Mount in a post-paint slot. The photo and its credit appear together. */
export default function RegionArt({ stateId, kind = 'line' }: { stateId: string; kind?: 'line' | 'photo' }) {
  const [data, setData] = useState<RegionManifest | null>(null)
  const [failed, setFailed] = useState('')
  useEffect(() => {
    let active = true
    void regions().then((result) => { if (active) setData(result) })
    return () => { active = false }
  }, [])
  const asset = data?.[stateId]
  const path = kind === 'photo' ? asset?.photo : asset?.lineArt
  if (!asset || !path || path === failed) return null
  return <figure className={`regional-${kind}`}>
    <img src={base + path} alt="" width={asset.width} height={asset.height} decoding="async" onError={() => setFailed(path)} />
    {kind === 'photo' && <figcaption className="meta">
      <a href={asset.sourceUrl} target="_blank" rel="noreferrer">{asset.credit} · {asset.licence}</a>
    </figcaption>}
  </figure>
}
