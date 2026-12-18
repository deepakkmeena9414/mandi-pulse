const base = import.meta.env.BASE_URL

/** Only activated shells have a positive sequence number. The predecessor can still be cached. */
export async function cachedManifest() {
  try {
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
    if (!active) return
    const response = await caches.match(base + 'regions/manifest.json', { cacheName: active })
    if (!response?.ok) return
    return { cacheName: active, response }
  } catch { return undefined }
}

export type ManifestLookup = typeof cachedManifest
