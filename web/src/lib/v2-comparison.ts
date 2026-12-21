import type { V2Catalogue, V2District, V2Manifest, V2Observation, V2Quotes, V2State } from './contracts'
import { jsonResponse } from './json-response'
import { localDataIsCurrent } from './local-data'
import { v2DistrictMarkets } from './market-data'
import { validatedV2CacheName as v2CacheName } from './v2-reader'
import { id, record, requireValid } from './published-checks'
import * as check from './validate-v2'

export type { V2ErrorCode } from './validate-v2'
export { V2LoadError } from './validate-v2'

const root = 'data/v2/'
const latestPath = root + 'latest.json'
const healthPath = root + 'health.json'

const kib = 1024
export const v2RawLimits = {
  pointer: 24 * kib, health: 16 * kib, catalogue: 24 * kib, state: 64 * kib,
  district: 512 * kib, quotes: 2048 * kib, history: 1024 * kib, detail: 1024 * kib, smallDetail: 64 * kib,
}

const url = (path: string) => new URL(import.meta.env.BASE_URL + path, window.location.origin).href

async function body(response: Response, limit: number, path: string): Promise<unknown> {
  const stream = response.body?.getReader()
  if (!stream) throw new check.V2LoadError('invalid', path)
  let size = 0
  const decoder = new TextDecoder('utf-8', { fatal: true })
  const text: string[] = []
  try {
    while (true) {
      const { done, value } = await stream.read()
      if (done) break
      size += value.byteLength
      if (size > limit) {
        void stream.cancel().catch(() => {})
        throw new check.V2LoadError('oversized', path)
      }
      text.push(decoder.decode(value, { stream: true }))
    }
    text.push(decoder.decode())
    return JSON.parse(text.join('')) as unknown
  } catch (error) {
    if (error instanceof check.V2LoadError) throw error
    throw new check.V2LoadError('invalid', path)
  } finally {
    stream.releaseLock()
  }
}

async function request(path: string, limit: number, stable = false) {
  let response: Response
  try {
    response = await fetch(url(path), { cache: stable ? 'no-store' : 'default' })
  } catch {
    throw new check.V2LoadError('unavailable', path)
  }
  if (!response.ok) {
    throw new check.V2LoadError(response.status === 404 && !stable ? 'retired' : 'unavailable', path)
  }
  return body(response, limit, path)
}

type DocumentScope = { releaseId: string; stateId?: string; districtId?: string; cropId?: string; partId?: string }

export function verify<T>(value: unknown, path: string, scope: DocumentScope, validate: (value: unknown) => T) {
  return check.checked(path, () => {
    requireValid(record(value))
    for (const [field, expected] of Object.entries(scope)) {
      if (value[field] !== expected) throw new check.V2LoadError('scope', path)
    }
    return validate(value)
  })
}

export const cacheKey = (key: string) => url('__saved/v2/' + key)
const selectionLimit = v2RawLimits.pointer + v2RawLimits.health + v2RawLimits.catalogue +
  v2RawLimits.state + v2RawLimits.district + v2RawLimits.quotes + 2048

export async function saved(key: string, limit: number) {
  if (!localDataIsCurrent()) return null
  try {
    const response = await caches.match(cacheKey(key), { cacheName: v2CacheName })
    const value = response ? await body(response, limit, key) : null
    return localDataIsCurrent() ? value : null
  } catch {
    return null
  }
}

export async function save(key: string, document: unknown, checkedAt?: number, isActive?: () => boolean) {
  if (!localDataIsCurrent()) return false
  try {
    const path = cacheKey(key)
    const write = async () => {
      if (!localDataIsCurrent()) return false
      const cache = await caches.open(v2CacheName)
      const current = checkedAt === undefined ? undefined : await cache.match(path)
      if (!localDataIsCurrent()) return false
      if (checkedAt !== undefined && Number(current?.headers.get('x-mandi-checked-at')) > checkedAt) return true
      const headers = checkedAt === undefined ? undefined : { 'x-mandi-checked-at': String(checkedAt) }
      // Navigation may have cancelled the selection while waiting for the lock or cache.
      if (isActive && !isActive()) return false
      await cache.put(path, jsonResponse(document, headers))
      return true
    }
    // Browser locks serialize selection writes across tabs. The response replacement
    // remains atomic when Web Locks are unavailable.
    return await (checkedAt !== undefined && navigator.locks ? navigator.locks.request(path, write) : write())
  } catch {
    return false
  }
}

export interface V2Entry {
  pointer: V2Manifest
  catalogue: V2Catalogue
  health: ReturnType<typeof check.health> | null
  checkedAt: number
}

export interface V2Selection {
  stateId: string
  districtId: string
  cropId: string
}

export interface V2Comparison {
  entry: V2Entry
  state: V2State
  district: V2District
  cropId: string
  availableCrops: V2State['crops']
  candidates: V2District['markets']
  observations: readonly V2Observation[]
  quoteShard: V2Quotes | null
}

export interface V2SelectionSnapshot {
  comparison: V2Comparison
  saved: boolean
  cacheUnavailable?: boolean
  error?: check.V2LoadError
}

export function knownState(entry: V2Entry, stateId: string) {
  const state = entry.catalogue.states.find(({ id }) => id === stateId)
  if (!state) throw new check.V2LoadError('scope', 'states')
  return state
}

function selectionId(selection: V2Selection) {
  const { stateId, districtId, cropId } = selection
  if (![stateId, districtId, cropId].every(id)) throw new check.V2LoadError('scope', 'selection')
  return `selection/${stateId}/${districtId}/${cropId}`
}

type Documents = Record<string, unknown>
type Transport = (path: string, limit: number) => Promise<unknown>

function savedDocuments(value: unknown, key: string) {
  if (!record(value) || value.selection !== key || typeof value.checkedAt !== 'number' ||
    !Number.isSafeInteger(value.checkedAt) || value.checkedAt < 0 || !record(value.releases) ||
    typeof value.releaseId !== 'string' || Object.keys(value.releases).length !== 1) return null
  const documents = value.releases[value.releaseId]
  if (!record(documents)) return null
  const pointer = check.checked(latestPath, () => check.manifest(documents[latestPath]))
  return pointer.releaseId === value.releaseId ? { documents, pointer, checkedAt: value.checkedAt } : null
}

const sameRelease = (pointer: V2Manifest, other: V2Manifest) =>
  pointer.releaseId === other.releaseId && check.checked(latestPath, () => check.releaseManifest(other, pointer))

export function entryFrom(pointer: V2Manifest, catalogue: V2Catalogue, report: unknown, checkedAt: number): V2Entry {
  let health: V2Entry['health'] = null
  try {
    const stable = check.health(report)
    if (check.healthMatches(stable, pointer)) health = stable
  } catch { /* Stable health may be missing or racing a release. */ }
  return { pointer, catalogue, health, checkedAt }
}

async function readCatalogue(pointer: V2Manifest, read: Transport) {
  const path = pointer.cataloguePath
  return verify(await read(path, v2RawLimits.catalogue), path, pointerScope(pointer), (value) => check.catalogue(value, pointer))
}

export const pointerScope = ({ releaseId }: V2Manifest): DocumentScope => ({ releaseId })

async function fetchPointerAndHealth() {
  const [verified, health] = await Promise.all([
    request(latestPath, v2RawLimits.pointer, true).then((value) => ({
      pointer: check.checked(latestPath, () => check.manifest(value)), checkedAt: Date.now(),
    })),
    request(healthPath, v2RawLimits.health, true).catch(() => null),
  ])
  return { ...verified, health }
}

type PointerCheck = Awaited<ReturnType<typeof fetchPointerAndHealth>>
let pendingPointer: Promise<PointerCheck> | undefined
let livePointer: PointerCheck | undefined
// Shared checks have one order, even if their shards or cache writes finish out of order.
// Saved pointers have no live verification. Wall time can tie and a rollback can have an older capture.
let sequence = 0
const verifications = new WeakMap<V2Manifest, number>()
export const verificationOrder = (entry?: V2Entry) => entry ? verifications.get(entry.pointer) ?? 0 : 0

if (typeof window !== 'undefined') {
  let online = navigator.onLine
  const invalidateOnTransition = () => {
    if (online === navigator.onLine) return
    online = navigator.onLine
    pendingPointer = undefined
    livePointer = undefined
  }
  window.addEventListener('offline', invalidateOnTransition)
  window.addEventListener('online', invalidateOnTransition)
}

function readPointerAndHealth(): Promise<PointerCheck> {
  if (pendingPointer) return pendingPointer
  livePointer = undefined
  const pending = fetchPointerAndHealth().then((verified) => {
    if (pendingPointer === pending) {
      verifications.set(verified.pointer, ++sequence)
      return livePointer = verified
    }
    if (navigator.onLine) return readPointerAndHealth()
    throw new check.V2LoadError('unavailable', latestPath)
  }).finally(() => {
    if (pendingPointer === pending) pendingPointer = undefined
  })
  pendingPointer = pending
  return pending
}

export async function loadEntry(): Promise<V2Entry> {
  return (await openPicker()).entry
}

/** Check mutable health against the same immutable release, without opening other shards. */
export async function recheckHealth(entry: V2Entry): Promise<V2Entry['health']> {
  try {
    const report = check.health(await request(healthPath, v2RawLimits.health, true))
    return check.healthMatches(report, entry.pointer) ? report : null
  } catch {
    return null
  }
}

export function assertState(entry: V2Entry, state: V2State) {
  if (state.releaseId !== entry.pointer.releaseId) throw new check.V2LoadError('scope', 'states')
  return knownState(entry, state.stateId)
}

// Preserve the packed wire representation for the next selection's offline snapshot.
const stateDocuments = new WeakMap<V2State, unknown>()
const statePath = (pointer: V2Manifest, id: string) => `${pointer.basePath}states/${id}.json`
const districtPath = (pointer: V2Manifest, id: string) => `${pointer.basePath}districts/${id}.json`

async function readState(entry: V2Entry, stateId: string, read: Transport) {
  knownState(entry, stateId)
  const { pointer } = entry
  const path = statePath(pointer, stateId)
  const document = await read(path, v2RawLimits.state)
  const state = verify(document, path, { ...pointerScope(pointer), stateId },
    (value) => check.state(value, pointer, stateId))
  if (state !== document) stateDocuments.set(state, document)
  return state
}

async function readDistrict(entry: V2Entry, state: V2State, districtId: string, read: Transport) {
  const stateInfo = assertState(entry, state)
  if (!state.districts.some(({ id }) => id === districtId)) throw new check.V2LoadError('scope', 'districts')
  const { pointer } = entry
  const path = districtPath(pointer, districtId)
  return verify(await read(path, v2RawLimits.district), path, { ...pointerScope(pointer), stateId: state.stateId, districtId },
    (value) => check.district(value, pointer, state, districtId, stateInfo.sourceLabels))
}

async function compare(entry: V2Entry, state: V2State, district: V2District, cropId: string, read: Transport): Promise<V2Comparison> {
  const { pointer } = entry
  const crop = state.crops.find(({ id }) => id === cropId)
  if (!crop || district.releaseId !== pointer.releaseId || district.stateId !== state.stateId) {
    throw new check.V2LoadError('scope', 'comparison')
  }
  const candidates = v2DistrictMarkets(district, cropId)
  const availability = district.availability.find((item) => item.cropId === cropId)
  const result: V2Comparison = {
    entry, state, district, cropId, candidates, observations: [], quoteShard: null,
    availableCrops: state.crops.filter(({ id }) => district.availability.some((item) =>
      item.cropId === id && item.fresh + item.carried > 0)),
  }
  if (!availability || availability.fresh + availability.carried === 0) return result
  const path = `${pointer.basePath}quotes/${state.stateId}/${cropId}.json`
  const { observations, document } = verify(await read(path, v2RawLimits.quotes), path,
    { ...pointerScope(pointer), stateId: state.stateId, cropId }, (value) => check.quotes(value, pointer, state, cropId))
  const candidateIds = new Set(candidates.map(({ id }) => id))
  const local = observations.filter(({ marketId }) => candidateIds.has(marketId))
  check.checked(path, () => {
    const datedLots = new Map<string, number>()
    const comparable = new Set<string>()
    for (const row of local) {
      const key = JSON.stringify([row.variety, row.grade])
      const dated = JSON.stringify([key, row.arrivalDate])
      const count = (datedLots.get(dated) ?? 0) + 1
      datedLots.set(dated, count)
      if (count >= 2) comparable.add(key)
    }
    const fresh = local.filter(({ carriedForward }) => !carriedForward).length
    requireValid(fresh === availability.fresh && local.length - fresh === availability.carried &&
      local.map(({ arrivalDate }) => arrivalDate).sort().at(-1) === availability.lastQuoteDate &&
      comparable.size === availability.comparableLots)
  })
  return { ...result, observations: local, quoteShard: document }
}

async function assemble(pointer: V2Manifest, health: unknown, checkedAt: number, selection: V2Selection, read: Transport) {
  const entry = entryFrom(pointer, await readCatalogue(pointer, read), health, checkedAt)
  const state = await readState(entry, selection.stateId, read)
  const district = await readDistrict(entry, state, selection.districtId, read)
  return compare(entry, state, district, selection.cropId, read)
}

function commit(key: string, comparison: V2Comparison, documents: Documents, isActive?: () => boolean) {
  const { entry: { pointer, checkedAt } } = comparison
  // One atomic Cache.put replaces the selection pointer and its complete release-scoped
  // payload. A failed write leaves the prior verified snapshot in place.
  return save(key, { selection: key, releaseId: pointer.releaseId, checkedAt, releases: { [pointer.releaseId]: documents } }, checkedAt, isActive)
}

type CachedSelection = NonNullable<ReturnType<typeof savedDocuments>>

async function readSavedSelection(key: string, selection: V2Selection) {
  try {
    const copy = savedDocuments(await saved(key, selectionLimit), key)
    if (!copy) return null
    const comparison = await assemble(copy.pointer, copy.documents[healthPath], copy.checkedAt, selection,
      async (path) => copy.documents[path])
    return localDataIsCurrent() ? { ...copy, comparison } : null
  } catch {
    return null
  }
}

async function stageSelection(selection: V2Selection, read: Transport,
  { pointer, health, checkedAt }: PointerCheck, cache?: Promise<CachedSelection | null>) {
  const cached = await cache
  const warm = cached && sameRelease(pointer, cached.pointer) ? cached.documents : null
  const documents: Documents = { [latestPath]: pointer, [healthPath]: health }
  const comparison = await assemble(pointer, health, checkedAt, selection, async (path, limit) => {
    const value = warm && Object.hasOwn(warm, path) ? warm[path] : await read(path, limit)
    documents[path] = value
    return value
  })
  return { comparison, documents }
}

/** A cold load or refresh of a saved selection. Reconnect uses one pointer check. */
export async function loadSelection(selection: V2Selection, options: {
  reconnect?: boolean
  isActive?: () => boolean
  showSaved?: (snapshot: V2SelectionSnapshot) => void
} = {}, read: Transport = request, confirm?: (retry: boolean) => Promise<PointerCheck>): Promise<V2SelectionSnapshot> {
  const key = selectionId(selection)
  const cache = readSavedSelection(key, selection)
  let pending = true
  const notify = options.showSaved
  if (notify) void cache.then((copy) => {
    if (copy && pending) notify({ comparison: copy.comparison, saved: true })
  }).catch(() => {})
  async function attempt(retry = false): Promise<V2SelectionSnapshot> {
    for (;;) {
      const checked = await (confirm ? confirm(retry) : readPointerAndHealth())
      if (options.isActive && !options.isActive()) throw new check.V2LoadError('unavailable', key)
      try {
        const { comparison, documents } = await stageSelection(selection, read, checked, cache)
        if (!confirm || checked === livePointer) {
          if (options.isActive && !options.isActive()) throw new check.V2LoadError('unavailable', key)
          return { comparison, saved: false, cacheUnavailable: !(await commit(key, comparison, documents, options.isActive)) }
        }
      } catch (error) {
        if (!confirm || checked === livePointer) throw error
      }
      // A newer check started while immutable selection files were loading.
      retry = true
    }
  }
  try {
    try {
      return await attempt()
    } catch (error) {
      if (!options.reconnect && error instanceof check.V2LoadError && error.code === 'retired') {
        return await attempt(true)
      }
      throw error
    }
  } catch (error) {
    const copy = await cache
    if (!copy || !localDataIsCurrent() || !(error instanceof check.V2LoadError)) throw error
    return { comparison: copy.comparison, saved: true, error }
  } finally {
    pending = false
  }
}

type KnownArea = { state?: V2State; district?: V2District }

async function browseArea(entry: V2Entry, read: Transport, stateId: string, districtId?: string | null,
  known?: KnownArea) {
  const info = entry.catalogue.states.find(({ id }) => id === stateId)
  if (!info) return { entry, state: undefined, district: undefined, step: 'state' } as const
  const { releaseId } = entry.pointer
  const state = known?.state?.releaseId === releaseId && known.state.stateId === stateId
    ? known.state : await readState(entry, stateId, read)
  const hasReports = info.hasComparison || info.hasGross
  const district = hasReports && districtId && state.districts.some(({ id }) => id === districtId)
    ? known?.district?.releaseId === releaseId && known.district.stateId === stateId && known.district.districtId === districtId
      ? known.district : await readDistrict(entry, state, districtId, read)
    : undefined
  return { entry, state, district, step: district ? 'crop' : hasReports && state.districts.length ? 'district' : 'coverage' } as const
}

/**
 * Picker reads start from the displayed entry when provided and are saved only after a complete selection.
 * If an immutable file retires, replace the session once for all picker stages.
 */
export async function openPicker(from?: V2Entry) {
  type Session = Awaited<ReturnType<typeof preparePicker>>
  let entry: V2Entry | undefined
  let retiredRelease: string | undefined
  let retried = false
  const prepare = (seed?: V2Entry) => preparePicker(seed).then((session) => {
    entry = session.entry
    return session
  })
  let sessionFailed = false
  let current = prepare(from)

  async function run<T>(load: (session: Session) => T | Promise<T>): Promise<T> {
    for (;;) {
      const pending = current
      try {
        const result = await load(await pending)
        if (pending === current) return result
      } catch (error) {
        if (pending !== current) continue
        if (retried || !(error instanceof check.V2LoadError) || error.code !== 'retired') throw error
        retried = true
        retiredRelease = entry?.pointer.releaseId
        // Only a rejected replacement session poisons the picker. A failed shard
        // can be retried using the other immutable files in the same session.
        current = prepare().catch((error: unknown) => {
          sessionFailed = true
          throw error
        })
      }
    }
  }

  await run((session) => session.entry)
  return {
    get entry() { return entry! },
    get sessionFailed() { return sessionFailed },
    loadState: (stateId: string) => run(({ entry, read }) => readState(entry, stateId, read)),
    loadArea: (stateId: string, districtId?: string | null, known?: KnownArea) =>
      run(({ entry, read }) => browseArea(entry, read, stateId, districtId, known)),
    loadDistrict: (state: V2State, districtId: string) => run(async ({ entry, read }) => {
      // Keep the choice from an old screen and revalidate its state in the new release.
      const selected = state.releaseId === retiredRelease ? await readState(entry, state.stateId, read) : state
      return readDistrict(entry, selected, districtId, read)
    }),
    async confirm(selection: V2Selection, reuse: boolean, isActive?: () => boolean, area?: KnownArea) {
      const { entry, read: fetchDocument } = await current
      const { pointer } = entry
      const { state, district } = area ?? {}
      // A refreshed picker can show verified documents from the comparison. Reuse only
      // their exact immutable paths, including when confirmation checks a different pointer.
      const read: Transport = async (path, limit) => {
        if (path === pointer.cataloguePath) return entry.catalogue
        if (state?.releaseId === pointer.releaseId && path === statePath(pointer, state.stateId)) {
          return stateDocuments.get(state) ?? state
        }
        if (district?.releaseId === pointer.releaseId && path === districtPath(pointer, district.districtId)) {
          return district
        }
        return fetchDocument(path, limit)
      }
      let checked: PointerCheck | undefined
      const verify = async (retry: boolean) => {
        checked = !retry && reuse && navigator.onLine && !pendingPointer && livePointer?.pointer === entry.pointer
          ? livePointer : await readPointerAndHealth()
        return checked
      }
      const missing = (error: unknown) => error instanceof check.V2LoadError && error.code === 'scope' &&
        ['states', 'districts', 'comparison'].includes(error.path)
      const result = await loadSelection(selection, { isActive }, read, verify).catch((error: unknown) => {
        if (!missing(error)) throw error
      })
      if (result && !missing(result.error)) return result
      if (!checked) throw new check.V2LoadError('unavailable', latestPath)
      const { health, checkedAt } = checked
      const successor = entryFrom(checked.pointer, await readCatalogue(checked.pointer, read), health, checkedAt)
      return { area: await browseArea(successor, read, selection.stateId, selection.districtId) }
    },
    async select(selection: V2Selection): Promise<V2SelectionSnapshot> {
      const key = selectionId(selection)
      try {
        const { comparison, documents } = await run(({ entry, health, read }) =>
          stageSelection(selection, read, { ...entry, health }))
        return { comparison, saved: false, cacheUnavailable: !(await commit(key, comparison, documents)) }
      } catch (error) {
        const copy = await readSavedSelection(key, selection)
        if (!copy || !(error instanceof check.V2LoadError)) throw error
        return { comparison: copy.comparison, saved: true, error }
      }
    },
  }
}

async function preparePicker(from?: V2Entry) {
  const documents = new Map<string, Promise<unknown>>()
  const read: Transport = (path, limit) => {
    const cached = documents.get(path)
    if (cached) return cached
    const pending = request(path, limit).catch((error: unknown) => {
      documents.delete(path)
      throw error
    })
    documents.set(path, pending)
    return pending
  }
  if (from) return { entry: from, health: from.health, read }
  const { pointer, health, checkedAt } = await readPointerAndHealth()
  const entry = entryFrom(pointer, await readCatalogue(pointer, read), health, checkedAt)
  return { entry, health, read }
}

export async function resource<T>(path: string, limit: number, scope: DocumentScope, validate: (value: unknown) => T) {
  const key = `detail/${path}`
  const cached = await saved(key, limit)
  if (cached !== null) {
    try {
      return verify(cached, path, scope, validate)
    } catch { /* Re-fetch an invalid cached detail. */ }
  }
  const value = await request(path, limit)
  const result = verify(value, path, scope, validate)
  await save(key, value)
  return result
}

export async function loadAboutPointer(offline: boolean, selection?: V2Selection) {
  if (!offline) {
    try {
      return (await loadEntry()).pointer
    } catch { /* A validated selection or Health may have a pointer for offline use. */ }
  }
  if (selection) {
    try {
      const copy = await readSavedSelection(selectionId(selection), selection)
      if (copy) return copy.pointer
    } catch { /* The stored selection is no longer valid. */ }
  }
  try {
    return check.manifest(await saved('public-manifest', v2RawLimits.pointer))
  } catch {
    return null
  }
}

/** One refresh per offline → online transition. Repeated browser events are ignored. */
export function watchReconnect(refresh: () => void) {
  let offline = !navigator.onLine
  const connected = () => {
    if (!offline || !navigator.onLine) return
    offline = false
    refresh()
  }
  const disconnected = () => { offline = true }
  window.addEventListener('online', connected)
  window.addEventListener('offline', disconnected)
  return () => {
    window.removeEventListener('online', connected)
    window.removeEventListener('offline', disconnected)
  }
}
