const base = import.meta.env.BASE_URL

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

export async function cachedManifest() {
  try {
    const cacheName = await activeShellCache()
    if (!cacheName) return
    const response = await caches.match(base + 'regions/manifest.json', { cacheName })
    if (!response?.ok) return
    return { cacheName, manifest: await response.json() as unknown }
  } catch { return undefined }
}

export type CachedManifest = NonNullable<Awaited<ReturnType<typeof cachedManifest>>>
