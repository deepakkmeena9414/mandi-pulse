import { validateRegionManifest } from './region-manifest'
import type { RegionAsset } from './region-manifest'

const base = import.meta.env.BASE_URL

export interface CachedRegion {
  asset: RegionAsset
  art?: string
  photo?: string
}

async function activeShellCache() {
  let active: string | undefined
  let newest = 0
  for (const cacheName of await caches.keys()) {
    if (!/^mandi-pulse-shell-[a-f0-9]{16}$/.test(cacheName)) continue
    const marker = await caches.match(base + '__shell/install', { cacheName })
    const activation = (await marker?.json())?.activation
    if (typeof activation === 'number' && activation > newest) {
      newest = activation
      active = cacheName
    }
  }
  return active
}

async function readImage(cacheName: string, path: string, mime: string) {
  const image = await caches.match(base + path, { cacheName })
  if (!image?.ok || image.headers.get('content-type')?.split(';')[0] !== mime) return
  let binary = ''
  for (const byte of new Uint8Array(await image.arrayBuffer())) binary += String.fromCharCode(byte)
  return `data:${mime};base64,${btoa(binary)}`
}

async function readPhoto(cacheName: string, asset: RegionAsset) {
  if (!asset.photo || !asset.photoSmall) return undefined
  const large = matchMedia('(min-width: 768px) and (pointer: fine)').matches
    ? await readImage(cacheName, asset.photo, 'image/jpeg') : undefined
  return large ?? readImage(cacheName, asset.photoSmall.path, 'image/jpeg')
}

/** Read only the active shell's artwork. A cache miss leaves the placeholder in place. */
export async function readCachedRegion(stateId: string, photoAllowed: boolean): Promise<CachedRegion | undefined> {
  try {
    const cacheName = await activeShellCache()
    if (!cacheName) return
    const manifest = await caches.match(base + 'regions/manifest.json', { cacheName })
    const asset = manifest?.ok ? validateRegionManifest(await manifest.json())?.[stateId] : undefined
    if (!asset) return
    const [art, photo] = await Promise.all([
      readImage(cacheName, asset.art, 'image/svg+xml'), photoAllowed ? readPhoto(cacheName, asset) : undefined,
    ])
    return { asset, art, photo }
  } catch { return undefined }
}
