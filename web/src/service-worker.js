/* global self, caches, fetch, Request, Response, URL, MessageChannel, setTimeout, clearTimeout */
const shell = /* @shell */ []
const art = /* @art */ []
const digests = /* @digests */ []
const version = /* @version */ ''
const scope = self.registration.scope
const cachePrefix = 'mandi-pulse-shell-'
const cacheName = cachePrefix + version
const shellCache = /^mandi-pulse-shell-[a-f0-9]{16}$/
const installKey = new URL('__shell/install', scope).href
const shellUrls = new Set(shell.map((path) => new URL(path, scope).href))
const artUrls = new Set(art.map((path) => new URL(path, scope).href))
const regionUrl = new URL('regions/', scope).href
const optionalScene = /\/(?:road-to-mandi|grain-in-hands|mandi-yard|crop-growing)-[\w-]+\.svg$/
const regionalAsset = /\.(avif|webp|jpe?g|png|svg)$/i
const indexUrl = new URL('index.html', scope).href
const assetsUrl = new URL('assets/', scope).href

function jsonResponse(value) {
  const body = JSON.stringify(value)
  if (body === undefined) throw new TypeError('Value is not JSON serializable')
  return new Response(body, { headers: { 'Content-Type': 'application/json' } })
}

async function verifiedResponse(url, expected) {
  const request = new Request(url, { cache: 'no-cache', mode: 'same-origin', redirect: 'error' })
  const response = await fetch(request)
  if (response.status !== 200 || response.type !== 'basic' || response.redirected || response.url !== url) {
    throw new Error('Invalid shell response: ' + url)
  }
  const bytes = await response.clone().arrayBuffer()
  const digest = await self.crypto.subtle.digest('SHA-256', bytes)
  const hex = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
  if (hex !== expected) throw new Error('Shell digest mismatch: ' + url)
  return response
}

async function installShell(firstInstall) {
  // Keep the install snapshot across worker restarts and leave later installs alone.
  const older = (await caches.keys()).filter((name) => shellCache.test(name) && name !== cacheName)
  try {
    const cache = await caches.open(cacheName)
    // Wait for every write to settle before deleting a failed candidate.
    const results = await Promise.allSettled([...shellUrls].map(async (url, index) => {
      await cache.put(url, await verifiedResponse(url, digests[index]))
    }))
    const failure = results.find(({ status }) => status === 'rejected')
    if (failure) throw failure.reason
    await cache.put(installKey, jsonResponse({ firstInstall, older }))
  } catch (error) {
    await caches.delete(cacheName)
    throw error
  }
}

self.addEventListener('install', (event) => {
  event.waitUntil(installShell(!self.registration.active))
})

async function retainShells(installed) {
  const older = installed.older.filter((name) => shellCache.test(name) && name !== cacheName)
  let latestActivation = 0
  let predecessor
  let pilot
  for (const name of older) {
    const marker = await caches.match(installKey, { cacheName: name })
    // The live pilot kept one shell cache and left no metadata.
    if (!marker) {
      pilot ??= name
      continue
    }
    const { activation } = await marker.json()
    if (activation > latestActivation) {
      latestActivation = activation
      predecessor = name
    }
  }
  const current = await caches.open(cacheName)
  // An installed candidate has no activation number until it actually takes over.
  await current.put(installKey, jsonResponse({ ...installed, activation: latestActivation + 1 }))
  const keep = installed.firstInstall ? undefined : predecessor ?? pilot
  await Promise.allSettled(older.filter((name) => name !== keep).map((name) => caches.delete(name)))
}

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const marker = await caches.match(installKey, { cacheName })
    if (!marker) return
    const installed = await marker.json()
    if (installed.firstInstall) await self.clients.claim()
    // Keep the verified shell usable if metadata or cleanup is unavailable.
    await retainShells(installed).catch(() => {})
  })())
})

let checking = false
let approved = false

function canReload(client) {
  const channel = new MessageChannel()
  return new Promise((resolve) => {
    const finish = (ready) => {
      clearTimeout(timer)
      channel.port1.close()
      resolve(ready)
    }
    const timer = setTimeout(() => finish(false), 1500)
    channel.port1.onmessage = ({ data }) => finish(data === true)
    try {
      client.postMessage({ type: 'update-prepare' }, [channel.port2])
    } catch {
      finish(false)
    }
  })
}

async function appTabs() {
  const clients = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
  return clients.filter(({ url }) => url.startsWith(scope))
}

async function update(requester) {
  if (checking || approved) {
    requester.postMessage({ type: 'update-deferred' })
    return
  }
  checking = true
  let tabs = []
  try {
    tabs = await appTabs()
    if (!tabs.some(({ id }) => id === requester.id)) return
    const ready = await Promise.all(tabs.map(canReload))
    const initial = new Set(tabs.map(({ id }) => id))
    if (!ready.every(Boolean) || (await appTabs()).some(({ id }) => !initial.has(id))) return
    await self.skipWaiting()
    approved = true
  } finally {
    checking = false
    if (!approved) {
      for (const client of new Map([...tabs, requester].map((tab) => [tab.id, tab])).values()) {
        client.postMessage({ type: 'update-cancelled' })
      }
    }
  }
}

self.addEventListener('message', (event) => {
  if (event.data?.type === 'update-and-reload' && event.source?.url?.startsWith(scope)) {
    event.waitUntil(update(event.source))
  }
})

async function fromOldShell(request) {
  for (const name of await caches.keys()) {
    if (name === cacheName || !shellCache.test(name)) continue
    const response = await caches.match(request, { cacheName: name })
    if (response) return response
  }
}

async function optionalArt(request, immutable, current) {
  try {
    const cache = await caches.open(cacheName)
    const cached = await cache.match(request)
    if (immutable && cached) return cached
    if (immutable && !current) {
      const older = await fromOldShell(request)
      if (older) return older
    }
    try {
      const response = await fetch(request)
      const type = response.headers.get('Content-Type') || ''
      const typePattern = request.url.endsWith('.js') ? /^(?:text|application)\/javascript\b/
        : request.url.endsWith('.css') ? /^text\/css\b/ : /^image\/svg\+xml\b/
      const accepted = immutable ? typePattern.test(type) : /^(image\/|application\/json)/.test(type)
      if (accepted && (current || !immutable) && response.ok && response.type === 'basic' && !response.redirected) {
        await cache.put(request, response.clone()).catch(() => {})
      }
      return response
    } catch (error) {
      if (cached) return cached
      throw error
    }
  } catch {
    return Response.error()
  }
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET' || !request.url.startsWith(scope)) return
  const url = new URL(request.url)
  const navigation = request.mode === 'navigate' && (url.origin + url.pathname === scope || url.origin + url.pathname === indexUrl)
  const currentAsset = shellUrls.has(request.url)
  const olderAsset = request.url.startsWith(assetsUrl)
  const immutableArt = artUrls.has(request.url) || (olderAsset && optionalScene.test(url.pathname))
  const region = request.url.startsWith(regionUrl) && (request.url === regionUrl + 'manifest.json' || regionalAsset.test(url.pathname))
  if (immutableArt || region) {
    event.respondWith(optionalArt(request, immutableArt, artUrls.has(request.url)))
    return
  }
  if (!navigation && !currentAsset && !olderAsset) return
  event.respondWith((async () => {
    if (navigation || currentAsset) {
      const cache = await caches.open(cacheName)
      const response = await cache.match(navigation ? indexUrl : request.url)
      if (response) return response
    }
    if (olderAsset) {
      const response = await fromOldShell(request)
      if (response) return response
      return fetch(request, { cache: 'no-cache' })
    }
    return fetch(request)
  })())
})
