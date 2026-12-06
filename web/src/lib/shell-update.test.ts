import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { MessageChannel } from 'node:worker_threads'
import { expect, it, vi } from 'vitest'
import { createShellUpdates } from './shell-update'

const script = readFileSync(new URL('../service-worker.js', import.meta.url), 'utf8')
const scope = 'https://fixture.test/mandi-pulse/'

type WorkerEvent = {
  data?: unknown
  source?: { id: string; url: string }
  request?: { url: string; method: 'GET'; mode: 'cors' }
  waitUntil?: (task: Promise<void>) => void
  respondWith?: (task: Promise<Response>) => void
}
type WorkerListener = (event: WorkerEvent) => void

function setup() {
  const workerListeners = new Map<string, WorkerListener>()
  const clients: { id: string; url: string; postMessage: (message: unknown, ports?: MessagePort[]) => void }[] = []
  const updateJobs: Promise<void>[] = []
  const notifyController: (() => void)[] = []
  const skipWaiting = vi.fn(async () => notifyController.forEach((notify) => notify()))
  const oldAsset = 'https://fixture.test/mandi-pulse/assets/old.js'
  const assetCache = vi.fn(async (request: { url: string }) =>
    request.url === oldAsset ? new Response('old detail') : undefined)
  const network = vi.fn(async () => { throw new Error('Network disabled') })
  const cacheDelete = vi.fn()
  const worker = new EventTarget()
  const self = {
    registration: { scope },
    addEventListener: (type: string, listener: WorkerListener) => workerListeners.set(type, listener),
    clients: { matchAll: async () => clients },
    skipWaiting,
  }
  const sendToWorker = (data: unknown, source: WorkerEvent['source']) =>
    workerListeners.get('message')?.({ data, source, waitUntil: (job) => updateJobs.push(job) })
  runInNewContext(script.replace("/* @version */ ''", "'aaaaaaaaaaaaaaaa'"), {
    self, URL, MessageChannel, setTimeout, clearTimeout,
    caches: { keys: async () => ['mandi-pulse-shell-bbbbbbbbbbbbbbbb'], match: assetCache, delete: cacheDelete },
    fetch: network,
  })

  function tab(id: string) {
    const controller = {} as { controller: ServiceWorker | null }
    const container = Object.assign(new EventTarget(), controller, { controller: new EventTarget() as ServiceWorker })
    const waiting = Object.assign(new EventTarget(), {
      postMessage: (data: unknown) => sendToWorker(data, client),
    })
    // The waiting worker and its successor controller are represented by the
    // same ServiceWorker object in this client, as they are by the browser.
    const register = Object.assign(new EventTarget(), { waiting }) as unknown as ServiceWorkerRegistration
    const client = {
      id, url: scope,
      postMessage: (data: unknown, ports?: MessagePort[]) => {
        const event = Object.assign(new Event('message'), { data, source: waiting, ports: ports ?? [] })
        container.dispatchEvent(event)
      },
    }
    clients.push(client)
    notifyController.push(() => {
      container.controller = waiting as unknown as ServiceWorker
      Object.assign(register, { waiting: null })
      container.dispatchEvent(new Event('controllerchange'))
    })
    const reload = vi.fn()
    const update = createShellUpdates(reload)
    update.start(container as unknown as ServiceWorkerContainer, register)
    return { update, reload, container, client }
  }

  return { tab, clients, worker, updateJobs, notifyController, skipWaiting, sendToWorker, workerListeners, oldAsset, network, cacheDelete }
}

it('applies only explicit consent and reloads the accepting tab once', async () => {
  const sw = setup()
  const first = sw.tab('a')
  const second = sw.tab('b')
  expect(first.update.snapshot().status).toBe('waiting')
  sw.sendToWorker({ type: 'SKIP_WAITING' }, first.client)
  expect(sw.skipWaiting).not.toHaveBeenCalled()

  first.update.accept()
  await Promise.all(sw.updateJobs)
  expect(sw.skipWaiting).toHaveBeenCalledOnce()
  expect(first.reload).toHaveBeenCalledOnce()
  first.container.dispatchEvent(new Event('controllerchange'))
  expect(first.reload).toHaveBeenCalledOnce()
  expect(second.reload).not.toHaveBeenCalled()
  expect(second.update.snapshot().status).toBe('reload-ready')
  second.update.accept()
  expect(second.reload).toHaveBeenCalledOnce()
  expect(sw.skipWaiting).toHaveBeenCalledOnce()
})

it('blocks local consent and a second tab’s activation while a trip editor is open', async () => {
  const sw = setup()
  const first = sw.tab('a')
  const second = sw.tab('b')
  const finishEdit = second.update.beginEditing()
  expect(second.update.snapshot().editorOpen).toBe(true)
  second.update.accept()
  expect(sw.updateJobs).toHaveLength(0)
  first.update.accept()
  await Promise.all(sw.updateJobs)
  expect(first.update.snapshot().status).toBe('blocked')
  expect(first.reload).not.toHaveBeenCalled()
  expect(second.reload).not.toHaveBeenCalled()
  expect(sw.skipWaiting).not.toHaveBeenCalled()
  finishEdit?.()
  first.update.accept()
  await Promise.all(sw.updateJobs)
  expect(sw.skipWaiting).toHaveBeenCalledOnce()
  expect(first.reload).toHaveBeenCalledOnce()
  expect(second.reload).not.toHaveBeenCalled()
})

it('serializes simultaneous consent and keeps the other tab’s editor reserved until activation', async () => {
  const sw = setup()
  const first = sw.tab('a')
  const second = sw.tab('b')
  first.update.accept()
  second.update.accept()
  await Promise.all(sw.updateJobs)
  expect(sw.skipWaiting).toHaveBeenCalledOnce()
  expect(first.reload).toHaveBeenCalledOnce()
  expect(second.reload).not.toHaveBeenCalled()
  expect(second.update.snapshot().status).toBe('reload-ready')
  const finishEdit = second.update.beginEditing()
  second.update.accept()
  expect(second.reload).not.toHaveBeenCalled()
  finishEdit?.()
  second.update.accept()
  expect(second.reload).toHaveBeenCalledOnce()
})

it('keeps waiting when an older tab cannot acknowledge the preflight', async () => {
  const sw = setup()
  const first = sw.tab('a')
  sw.clients.push({ id: 'legacy', url: scope, postMessage: () => {} })
  first.update.accept()
  await Promise.all(sw.updateJobs)
  expect(first.update.snapshot().status).toBe('blocked')
  expect(sw.skipWaiting).not.toHaveBeenCalled()
})

it('serves an older hashed asset from its shell cache without intercepting v2 data', async () => {
  const sw = setup()
  let response: Promise<Response> | undefined
  const respondWith = vi.fn((task: Promise<Response>) => { response = task })
  const fetch = sw.workerListeners.get('fetch')!
  fetch({ request: { url: sw.oldAsset, method: 'GET', mode: 'cors' }, respondWith })
  expect(await (await response)?.text()).toBe('old detail')
  for (const path of ['latest.json', 'gross/mp/index.json', 'geography/anchors.json', 'history/mp/soybean/001.json']) {
    fetch({ request: { url: scope + 'data/v2/' + path, method: 'GET', mode: 'cors' }, respondWith })
  }
  expect(respondWith).toHaveBeenCalledOnce()
  expect(sw.network).not.toHaveBeenCalled()
  expect(sw.cacheDelete).not.toHaveBeenCalled()
})
