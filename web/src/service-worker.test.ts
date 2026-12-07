import { createHash, webcrypto } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { expect, it, vi } from 'vitest'
import { createShellUpdates } from './lib/shell-update'

const source = readFileSync(new URL('./service-worker.js', import.meta.url), 'utf8')
const scope = 'https://fixture.test/mandi-pulse/'
const a = 'a'.repeat(16)
const b = 'b'.repeat(16)
const c = 'c'.repeat(16)
const shellName = (version: string) => 'mandi-pulse-shell-' + version
const installKey = scope + '__shell/install'
class FloorResponse extends Response {}
Object.defineProperty(FloorResponse, 'json', { value: undefined })
const shellFiles = (version: string) => ({
  'index.html': `<meta http-equiv="Content-Security-Policy" content="script-src 'self'"><script src="assets/${version}.js"></script>`,
  'manifest.webmanifest': '{}',
  'favicon.svg': '<svg/>',
  [`assets/${version}.js`]: `export default '${version}'`,
})
const address = (request: string | { url: string }) => typeof request === 'string' ? request : request.url

function basic(body: string, url: string, init?: ResponseInit) {
  return Object.defineProperties(new Response(body, init), { url: { value: url }, type: { value: 'basic', configurable: true } })
}

function harness() {
  const store = new Map<string, Map<string, Response>>()
  const assetFailures = new Map<string, Response>()
  const remove = vi.fn(async (name: string) => store.delete(name))
  const claim = vi.fn(async () => {})
  const skipWaiting = vi.fn(async () => {})
  const names = () => [...store.keys()].filter((name) => /^mandi-pulse-shell-[a-f0-9]{16}$/.test(name)).sort()

  function worker(version: string, active = false, art: string[] = []) {
    const files: Record<string, string> = shellFiles(version)
    const network = vi.fn(async (request: Request, options?: RequestInit) => {
      void options
      const path = address(request)
      const failure = assetFailures.get(path)
      const content = files[path.slice(scope.length)]
      return failure ?? (content === undefined ? basic('missing', path, { status: 404 }) : basic(content, path))
    })
    type Event = { request?: Request; waitUntil?: (task: Promise<void>) => void; respondWith?: (task: Promise<Response>) => void }
    const events = new Map<string, (event: Event) => void>()
    const registration = { scope, active: active ? {} : null }
    runInNewContext(source
      .replace("/* @version */ ''", JSON.stringify(version))
      .replace('/* @shell */ []', JSON.stringify(Object.keys(files)))
      .replace('/* @art */ []', JSON.stringify(art))
      .replace('/* @digests */ []', JSON.stringify(Object.values(files).map((file) =>
        createHash('sha256').update(file).digest('hex')))), {
      self: {
        registration, skipWaiting, clients: { claim }, crypto: webcrypto,
        addEventListener: (type: string, listener: (event: Event) => void) => events.set(type, listener),
      },
      URL, Request, Response: FloorResponse,
      fetch: network,
      caches: {
        keys: async () => [...store.keys()],
        delete: remove,
        match: async (request: string | Request, { cacheName }: { cacheName: string }) =>
          store.get(cacheName)?.get(address(request))?.clone(),
        open: async (cacheName: string) => {
          const cache = store.get(cacheName) ?? new Map<string, Response>()
          store.set(cacheName, cache)
          return {
            match: async (request: string | Request) => cache.get(address(request))?.clone(),
            put: async (request: string | Request, response: Response) => { cache.set(address(request), response.clone()) },
            addAll: async (urls: string[]) => {
              const responses = await Promise.all(urls.map((url) => network(new Request(url))))
              if (responses.some((response) => !response.ok || response.type === 'opaque')) {
                throw new TypeError('Cannot cache an unsuccessful or opaque response with addAll')
              }
              urls.forEach((url, index) => cache.set(url, responses[index]!))
            },
          }
        },
      },
    })
    const lifecycle = async (type: string) => {
      const jobs: Promise<void>[] = []
      events.get(type)?.({ waitUntil: (job) => jobs.push(job) })
      await Promise.all(jobs)
    }
    return {
      install: () => lifecycle('install'),
      activate: async () => {
        registration.active = {}
        await lifecycle('activate')
      },
      async fetch(url: string, mode = 'cors') {
        let response: Promise<Response> | undefined
        events.get('fetch')?.({
          request: { url, method: 'GET', mode } as Request,
          respondWith: (task) => { response = task },
        })
        return response
      },
      network,
    }
  }
  return { worker, store, names, assetFailures, claim, remove, skipWaiting }
}

it('claims a first tab after a worker restart without prompting or reloading', async () => {
  const sw = harness()
  const container = Object.assign(new EventTarget(), { controller: null as ServiceWorker | null })
  const registration = Object.assign(new EventTarget(), { waiting: null })
  const reload = vi.fn()
  const updates = createShellUpdates(reload)
  updates.start(container as unknown as ServiceWorkerContainer, registration as unknown as ServiceWorkerRegistration)
  sw.claim.mockImplementation(async () => {
    container.controller = new EventTarget() as ServiceWorker
    container.dispatchEvent(new Event('controllerchange'))
  })
  await sw.worker(a).install()
  const installed = sw.store.get(shellName(a))?.get(installKey)
  expect(installed?.headers.get('content-type')).toBe('application/json')
  expect(await installed?.clone().json()).toEqual({ firstInstall: true, older: [] })
  const restarted = sw.worker(a, true)
  await restarted.activate()
  const activated = sw.store.get(shellName(a))?.get(installKey)
  expect(activated?.headers.get('content-type')).toBe('application/json')
  expect(await activated?.clone().json()).toEqual({ firstInstall: true, older: [], activation: 1 })
  expect(container.controller).toBeTruthy()
  expect(updates.snapshot().status).toBe('idle')
  expect(reload).not.toHaveBeenCalled()
  expect(sw.skipWaiting).not.toHaveBeenCalled()
  const lazy = await restarted.fetch(scope + `assets/${a}.js`)
  expect(await lazy?.text()).toBe(shellFiles(a)[`assets/${a}.js`])
  expect(restarted.network).not.toHaveBeenCalled()
})

it('revalidates every shell request and installs and serves matching HTML with CSP', async () => {
  const sw = harness()
  const worker = sw.worker(a)
  await worker.install()
  expect(worker.network.mock.calls.map(([request]) => [request.url, request.cache]))
    .toEqual(Object.keys(shellFiles(a)).map((path) => [scope + path, 'no-cache']))
  const response = await worker.fetch(scope, 'navigate')
  expect(await response?.text()).toBe(shellFiles(a)['index.html'])
})

it.each(['stale index', '404', 'redirected', 'opaque'] as const)('rejects a %s precache response and removes the candidate cache', async (failure) => {
  const sw = harness()
  await sw.worker(a).install()
  await sw.worker(a, true).activate()
  const path = scope + 'index.html'
  const response = failure === 'stale index' ? basic(shellFiles(a)['index.html'], path)
    : basic(shellFiles(b)['index.html'], path, { status: failure === '404' ? 404 : 200 })
  if (failure === 'redirected') Object.defineProperty(response, 'redirected', { value: true })
  if (failure === 'opaque') Object.defineProperty(response, 'type', { value: 'opaque' })
  sw.assetFailures.set(path, response)
  await expect(sw.worker(b, true).install()).rejects.toThrow()
  expect(sw.names()).toEqual([shellName(a)])
  expect(sw.remove).toHaveBeenCalledWith(shellName(b))
  const oldIndex = await sw.worker(a, true).fetch(scope, 'navigate')
  expect(await oldIndex?.text()).toBe(shellFiles(a)['index.html'])
})

it('retains A/B after B activates and B/C after C activates without claiming during upgrades', async () => {
  const sw = harness()
  await sw.worker(a).install()
  await sw.worker(a, true).activate()
  sw.claim.mockClear()
  const unrelated = ['mandi-pulse-validated-v2', 'saved-release-a', 'mandi-pulse-shell-legacy']
  for (const name of unrelated) sw.store.set(name, new Map())
  await sw.worker(b, true).install()
  await sw.worker(b, true).activate()
  expect(sw.names()).toEqual([shellName(a), shellName(b)])
  await sw.worker(c, true).install()
  const newest = sw.worker(c, true)
  await newest.activate()
  expect(sw.names()).toEqual([shellName(b), shellName(c)])
  expect([...sw.store.keys()].sort()).toEqual([shellName(b), shellName(c), ...unrelated].sort())
  expect(sw.claim).not.toHaveBeenCalled()
  expect(sw.skipWaiting).not.toHaveBeenCalled()
  const previous = await newest.fetch(scope + `assets/${b}.js`)
  expect(await previous?.text()).toBe(shellFiles(b)[`assets/${b}.js`])
  const missing = await newest.fetch(scope + `assets/${a}.js`)
  expect(missing?.status).toBe(404)
  const [request, options] = newest.network.mock.calls[0]!
  expect(request.url).toBe(scope + `assets/${a}.js`)
  expect(options?.cache).toBe('no-cache')
})

it.each([false, true])('retains the active cache and discards a superseded waiting cache (unmarked pilot=%s)', async (pilot) => {
  const sw = harness()
  if (pilot) {
    sw.store.set(shellName(a), new Map([[scope + 'index.html', basic(shellFiles(a)['index.html'], scope + 'index.html')]]))
  } else {
    await sw.worker(a).install()
    await sw.worker(a, true).activate()
    sw.store.get(shellName(a))!.set(installKey, Response.json({ firstInstall: true, older: [], activation: 1 }))
  }
  await sw.worker(b, true).install()
  await sw.worker(c, true).install()
  await sw.worker(c, true).activate()
  expect(sw.names()).toEqual([shellName(a), shellName(c)])
})

it('finishes activation when deleting an obsolete cache fails', async () => {
  const sw = harness()
  await sw.worker(a).install()
  await sw.worker(a, true).activate()
  await sw.worker(b, true).install()
  await sw.worker(b, true).activate()
  await sw.worker(c, true).install()
  sw.remove.mockRejectedValueOnce(new Error('Delete failed'))
  await expect(sw.worker(c, true).activate()).resolves.toBeUndefined()
  expect(sw.remove).toHaveBeenCalledWith(shellName(a))
})


it('warms scene art on demand and keeps it across one shell update', async () => {
  const sw = harness()
  const scene = 'assets/road-to-mandi-fixture.svg'
  const url = scope + scene
  const first = sw.worker(a, false, [scene])
  await first.install()
  await first.activate()
  expect(first.network.mock.calls.map(([request]) => request.url)).not.toContain(url)

  sw.assetFailures.set(url, basic('<svg/>', url, { headers: { 'Content-Type': 'image/svg+xml' } }))
  expect(await (await first.fetch(url))?.text()).toBe('<svg/>')
  first.network.mockRejectedValue(new Error('Offline fixture'))
  expect(await (await first.fetch(url))?.text()).toBe('<svg/>')

  const second = sw.worker(b, true)
  await second.install()
  await second.activate()
  second.network.mockRejectedValue(new Error('Offline fixture'))
  expect(await (await second.fetch(url))?.text()).toBe('<svg/>')
})

it('does not store an HTML response served at an optional scene URL', async () => {
  const sw = harness()
  const scene = 'assets/crop-growing-fixture.svg'
  const url = scope + scene
  const worker = sw.worker(a, false, [scene])
  await worker.install()
  sw.assetFailures.set(url, basic('<html></html>', url, { headers: { 'Content-Type': 'text/html' } }))
  await worker.fetch(url)
  expect(sw.store.get(shellName(a))?.has(url)).toBe(false)
})

it.each([
  ['regions/manifest.json', 'application/json'],
  ['regions/art/mp-0123456789.svg', 'image/svg+xml'],
  ['regions/photo/mp-abcdef0123.jpg', 'image/jpeg'],
  ['assets/RegionArt-fixture.js', 'text/javascript'],
  ['assets/region-manifest-fixture.js', 'application/javascript'],
])('caches %s only when requested and serves it offline', async (path, type) => {
  const sw = harness()
  const worker = sw.worker(a, false, path.startsWith('assets/') ? [path] : [])
  const url = scope + path
  await worker.install()
  expect(worker.network.mock.calls.map(([request]) => request.url)).not.toContain(url)
  sw.assetFailures.set(url, basic('regional fixture', url, { headers: { 'Content-Type': type } }))
  expect(await (await worker.fetch(url))?.text()).toBe('regional fixture')
  expect(sw.store.get(shellName(a))?.has(url)).toBe(true)
  worker.network.mockRejectedValue(new Error('Offline fixture'))
  expect(await (await worker.fetch(url))?.text()).toBe('regional fixture')
})
