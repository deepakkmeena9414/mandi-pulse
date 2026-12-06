/* global self, caches, fetch, URL, MessageChannel, setTimeout, clearTimeout */
const shell = /* @shell */ []
const version = /* @version */ ''
const scope = self.registration.scope
const cachePrefix = 'mandi-pulse-shell-'
const cacheName = cachePrefix + version
const shellUrls = new Set(shell.map((path) => new URL(path, scope).href))
const indexUrl = new URL('index.html', scope).href
const assetsUrl = new URL('assets/', scope).href

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(cacheName).then((cache) => cache.addAll([...shellUrls])))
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
    if (name === cacheName || !/^mandi-pulse-shell-[a-f0-9]{16}$/.test(name)) continue
    const response = await caches.match(request, { cacheName: name })
    if (response) return response
  }
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET' || !request.url.startsWith(scope)) return
  const url = new URL(request.url)
  const navigation = request.mode === 'navigate' && (url.origin + url.pathname === scope || url.origin + url.pathname === indexUrl)
  const currentAsset = shellUrls.has(request.url)
  const olderAsset = request.url.startsWith(assetsUrl)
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
    }
    return fetch(request)
  })())
})
