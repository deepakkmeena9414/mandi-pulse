/* global self, caches, fetch, URL */
const shell = /* @shell */ []
const version = /* @version */ ''
const scope = self.registration.scope
const cachePrefix = 'mandi-pulse-shell-'
const cacheName = cachePrefix + version
const shellUrls = new Set(shell.map((path) => new URL(path, scope).href))
const indexUrl = new URL('index.html', scope).href

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(cacheName).then((cache) => cache.addAll([...shellUrls])))
})

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys()
    await Promise.all(names.filter((name) => name.startsWith(cachePrefix) && name !== cacheName)
      .map((name) => caches.delete(name)))
    await self.clients.claim()
  })())
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET' || !request.url.startsWith(scope)) return
  const url = new URL(request.url)
  const navigation = request.mode === 'navigate' && (url.origin + url.pathname === scope || url.origin + url.pathname === indexUrl)
  if (!navigation && !shellUrls.has(request.url)) return
  event.respondWith((async () => {
    const cache = await caches.open(cacheName)
    return await cache.match(navigation ? indexUrl : request.url) ?? fetch(request)
  })())
})
