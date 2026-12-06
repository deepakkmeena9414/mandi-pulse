import type { HistoryDay, Lot, V2Catalogue, V2District, V2HistoryPart, V2Manifest, V2Observation, V2Quotes, V2State } from './contracts'
import { trailingDates } from './calendar'
import { jsonResponse } from './json-response'
import { localDataIsCurrent } from './local-data'
import { sameLot, v2DistrictMarkets } from './market-data'
import { validatedV2CacheName as v2CacheName } from './published'
import { id, record, requireValid } from './validate'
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

function verify<T>(value: unknown, path: string, scope: DocumentScope, validate: (value: unknown) => T) {
  return check.checked(path, () => {
    requireValid(record(value))
    for (const [field, expected] of Object.entries(scope)) {
      if (value[field] !== expected) throw new check.V2LoadError('scope', path)
    }
    return validate(value)
  })
}

const cacheKey = (key: string) => url('__saved/v2/' + key)
const selectionLimit = v2RawLimits.pointer + v2RawLimits.health + v2RawLimits.catalogue +
  v2RawLimits.state + v2RawLimits.district + v2RawLimits.quotes + 2048

async function saved(key: string, limit: number) {
  if (!localDataIsCurrent()) return null
  try {
    const response = await caches.match(cacheKey(key), { cacheName: v2CacheName })
    const value = response ? await body(response, limit, key) : null
    return localDataIsCurrent() ? value : null
  } catch {
    return null
  }
}

async function save(key: string, document: unknown, checkedAt?: number) {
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

function knownState(entry: V2Entry, stateId: string) {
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

function entryFrom(pointer: V2Manifest, catalogue: V2Catalogue, report: unknown, checkedAt: number): V2Entry {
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

const pointerScope = ({ releaseId }: V2Manifest): DocumentScope => ({ releaseId })

async function readPointerAndHealth() {
  const [verified, health] = await Promise.all([
    request(latestPath, v2RawLimits.pointer, true).then((value) => ({
      pointer: check.checked(latestPath, () => check.manifest(value)), checkedAt: Date.now(),
    })),
    request(healthPath, v2RawLimits.health, true).catch(() => null),
  ])
  return { ...verified, health }
}

export async function loadEntry(): Promise<V2Entry> {
  return (await openPicker()).entry
}

function assertState(entry: V2Entry, state: V2State) {
  if (state.releaseId !== entry.pointer.releaseId) throw new check.V2LoadError('scope', 'states')
  return knownState(entry, state.stateId)
}

async function readState(entry: V2Entry, stateId: string, read: Transport) {
  knownState(entry, stateId)
  const { pointer } = entry
  const path = `${pointer.basePath}states/${stateId}.json`
  return verify(await read(path, v2RawLimits.state), path, { ...pointerScope(pointer), stateId },
    (value) => check.state(value, pointer, stateId))
}

async function readDistrict(entry: V2Entry, state: V2State, districtId: string, read: Transport) {
  const stateInfo = assertState(entry, state)
  if (!state.districts.some(({ id }) => id === districtId)) throw new check.V2LoadError('scope', 'districts')
  const { pointer } = entry
  const path = `${pointer.basePath}districts/${districtId}.json`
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

function commit(key: string, comparison: V2Comparison, documents: Documents) {
  const { entry: { pointer, checkedAt } } = comparison
  // One atomic Cache.put replaces the selection pointer and its complete release-scoped
  // payload. A failed write leaves the prior verified snapshot in place.
  return save(key, { selection: key, releaseId: pointer.releaseId, checkedAt, releases: { [pointer.releaseId]: documents } }, checkedAt)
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

async function attempt(selection: V2Selection, key: string, cache: Promise<CachedSelection | null>): Promise<V2SelectionSnapshot> {
  const { pointer, health, checkedAt } = await readPointerAndHealth()
  const cached = await cache
  const warm = cached && sameRelease(pointer, cached.pointer) ? cached.documents : null
  const documents: Documents = { [latestPath]: pointer, [healthPath]: health }
  const comparison = await assemble(pointer, health, checkedAt, selection, async (path, limit) => {
    const value = warm && Object.hasOwn(warm, path) ? warm[path] : await request(path, limit)
    documents[path] = value
    return value
  })
  return { comparison, saved: false, cacheUnavailable: !(await commit(key, comparison, documents)) }
}

/** A cold load or refresh of a saved selection. Reconnect uses one pointer check. */
export async function loadSelection(selection: V2Selection, options: {
  reconnect?: boolean
  showSaved?: (snapshot: V2SelectionSnapshot) => void
} = {}): Promise<V2SelectionSnapshot> {
  const key = selectionId(selection)
  const cache = readSavedSelection(key, selection)
  let pending = true
  const notify = options.showSaved
  if (notify) void cache.then((copy) => {
    if (copy && pending) notify({ comparison: copy.comparison, saved: true })
  }).catch(() => {})
  try {
    try {
      return await attempt(selection, key, cache)
    } catch (error) {
      if (!options.reconnect && error instanceof check.V2LoadError && error.code === 'retired') {
        return await attempt(selection, key, cache)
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

/**
 * Picker reads are staged in this entry’s session and saved only after a complete selection.
 * If an immutable file retires, replace the session once for all picker stages.
 */
export async function openPicker() {
  type Session = Awaited<ReturnType<typeof preparePicker>>
  let entry: V2Entry | undefined
  let retiredRelease: string | undefined
  let retried = false
  const prepare = () => preparePicker().then((session) => {
    entry = session.entry
    return session
  })
  let current = prepare()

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
        current = prepare()
      }
    }
  }

  await run((session) => session.entry)
  return {
    get entry() { return entry! },
    loadState: (stateId: string) => run(({ entry, read }) => readState(entry, stateId, read)),
    loadDistrict: (state: V2State, districtId: string) => run(async ({ entry, read }) => {
      // Keep the choice from an old screen and revalidate its state in the new release.
      const selected = state.releaseId === retiredRelease ? await readState(entry, state.stateId, read) : state
      return readDistrict(entry, selected, districtId, read)
    }),
    async select(selection: V2Selection): Promise<V2SelectionSnapshot> {
      const key = selectionId(selection)
      try {
        const { comparison, documents } = await run(async ({ entry: { pointer, checkedAt }, health, read }) => {
          const documents: Documents = { [latestPath]: pointer, [healthPath]: health }
          const comparison = await assemble(pointer, health, checkedAt, selection, async (path, limit) => {
            const value = await read(path, limit)
            documents[path] = value
            return value
          })
          return { comparison, documents }
        })
        return { comparison, saved: false, cacheUnavailable: !(await commit(key, comparison, documents)) }
      } catch (error) {
        const copy = await readSavedSelection(key, selection)
        if (!copy || !(error instanceof check.V2LoadError)) throw error
        return { comparison: copy.comparison, saved: true, error }
      }
    },
  }
}

async function preparePicker() {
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
  const { pointer, health, checkedAt } = await readPointerAndHealth()
  const entry = entryFrom(pointer, await readCatalogue(pointer, read), health, checkedAt)
  return { entry, health, read }
}

async function resource<T>(path: string, limit: number, scope: DocumentScope, validate: (value: unknown) => T) {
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

export function loadReleaseManifest(entry: V2Entry) {
  const { pointer } = entry
  return resource(pointer.basePath + 'manifest.json', v2RawLimits.pointer, pointerScope(pointer),
    (value) => check.releaseManifest(value, pointer))
}

export async function loadHealth(entry: V2Entry) {
  const { pointer } = entry
  const release = await resource(pointer.basePath + 'health.json', v2RawLimits.detail, pointerScope(pointer),
    (value) => check.releaseHealth(value, pointer))
  return { release, status: entry.health ?? release }
}

export function loadStateHealth(entry: V2Entry, state: V2State) {
  assertState(entry, state)
  const { pointer } = entry
  return resource(`${pointer.basePath}health/${state.stateId}.json`, v2RawLimits.detail,
    { ...pointerScope(pointer), stateId: state.stateId }, (value) => check.stateHealth(value, pointer, state))
}

export function loadAnchors(entry: V2Entry) {
  const { pointer, catalogue } = entry
  return resource(pointer.basePath + catalogue.anchorsPath, v2RawLimits.smallDetail, pointerScope(pointer),
    (value) => check.anchors(value, pointer, catalogue))
}

export function loadPolygons(entry: V2Entry, state: V2State) {
  if (!assertState(entry, state).hasPolygons) return Promise.resolve(null)
  const { pointer } = entry
  return resource(`${pointer.basePath}geography/polygons/${state.stateId}.json`, v2RawLimits.detail,
    { ...pointerScope(pointer), stateId: state.stateId }, (value) => check.polygons(value, pointer, state))
}

export function loadGrossIndex(entry: V2Entry, stateId: string) {
  if (!knownState(entry, stateId).hasGross) return Promise.resolve(null)
  const { pointer } = entry
  return resource(`${pointer.basePath}gross/${stateId}/index.json`, v2RawLimits.smallDetail,
    { ...pointerScope(pointer), stateId }, (value) => check.grossIndex(value, pointer, stateId))
}

function grossPartRef(index: Awaited<ReturnType<typeof loadGrossIndex>>, cropId: string, partId?: string) {
  const crop = index?.crops.find(({ id }) => id === cropId)
  return partId === undefined ? crop?.parts[0] : crop?.parts.find(({ id }) => id === partId)
}

function grossSelectionKey(stateId: string, cropId: string, partId?: string) {
  if (![stateId, cropId, ...(partId === undefined ? [] : [partId])].every(id)) {
    throw new check.V2LoadError('scope', 'gross')
  }
  const page = partId === undefined ? 'first' : `parts/${partId}`
  return `gross-selection/${stateId}/${cropId}/${page}`
}

export async function loadGross(entry: V2Entry, stateId: string, cropId: string, partId?: string) {
  const key = grossSelectionKey(stateId, cropId, partId)
  const state = knownState(entry, stateId)
  const index = await loadGrossIndex(entry, stateId)
  const part = grossPartRef(index, cropId, partId)
  if (!part) return null
  const { pointer } = entry
  const result = await resource(`${pointer.basePath}gross/${stateId}/${cropId}/${part.id}.json`, v2RawLimits.detail,
    { ...pointerScope(pointer), stateId, cropId, partId: part.id }, (value) => check.grossPart(value, pointer, state, cropId, part))
  await save(key, { entry, index, document: result.document }, entry.checkedAt)
  return result
}

/** Gross prices can reopen cold offline without a saved district or entry request. */
export async function loadSavedGross(stateId: string, cropId: string, partId?: string) {
  const key = grossSelectionKey(stateId, cropId, partId)
  const limit = v2RawLimits.pointer + v2RawLimits.catalogue + v2RawLimits.health + v2RawLimits.smallDetail + v2RawLimits.detail + 2048
  const copy = await saved(key, limit)
  try {
    requireValid(record(copy) && record(copy.entry) && typeof copy.entry.checkedAt === 'number' &&
      Number.isSafeInteger(copy.entry.checkedAt) && copy.entry.checkedAt >= 0)
    const pointer = check.manifest(copy.entry.pointer)
    const entry = entryFrom(pointer, check.catalogue(copy.entry.catalogue, pointer), copy.entry.health, copy.entry.checkedAt)
    const state = knownState(entry, stateId)
    requireValid(state.hasGross)
    const index = check.grossIndex(copy.index, pointer, stateId)
    const part = grossPartRef(index, cropId, partId)
    requireValid(part)
    return { entry, ...check.grossPart(copy.document, pointer, state, cropId, part), saved: true as const }
  } catch {
    return null
  }
}

const historyReads = new Map<string, Promise<V2HistoryPart>>()
const historyReferences = new Map<string, Promise<V2Quotes['history']>>()
const historyQueue: (() => void)[] = []
let historyActive = 0

async function historySlot<T>(load: () => Promise<T>) {
  if (historyActive < 2) historyActive++
  else await new Promise<void>((resolve) => historyQueue.push(resolve))
  try {
    return await load()
  } finally {
    const next = historyQueue.shift()
    if (next) next()
    else historyActive--
  }
}

function shareHistoryRead<T>(reads: Map<string, Promise<T>>, path: string, load: () => Promise<T>) {
  const existing = reads.get(path)
  if (existing) return existing
  const pending = historySlot(load).finally(() => { reads.delete(path) })
  reads.set(path, pending)
  return pending
}

export async function loadHistory(entry: V2Entry, state: V2State, cropId: string, marketId: string, lot: Lot,
  matchingQuoteShard?: V2Quotes | null) {
  assertState(entry, state)
  if (!state.marketIds.includes(marketId)) throw new check.V2LoadError('scope', 'history')
  const crop = state.crops.find(({ id }) => id === cropId)
  if (!crop) throw new check.V2LoadError('scope', 'history')
  const { pointer } = entry
  const scope = { ...pointerScope(pointer), stateId: state.stateId, cropId }
  const base = `${pointer.basePath}history/${state.stateId}/${cropId}/`
  let references: V2Quotes['history'] = []
  if (crop.hasQuotes) {
    const path = `${pointer.basePath}quotes/${state.stateId}/${cropId}.json`
    const validate = (value: unknown) => check.quotes(value, pointer, state, cropId).document.history
    references = matchingQuoteShard ? verify(matchingQuoteShard, path, scope, validate)
      : await shareHistoryRead(historyReferences, path, () => resource(path, v2RawLimits.quotes, scope, validate))
  } else if (crop.hasHistoryDirectory) {
    const path = base + 'index.json'
    references = await shareHistoryRead(historyReferences, path, () => resource(path, v2RawLimits.smallDetail, scope,
      (value) => check.historyDirectory(value, pointer, state, cropId)))
  }
  const match = references.find(([first, last, , split]) => marketId >= first && marketId <= last &&
    (!split || (split[0] === lot.variety && split[1] === lot.grade)))
  if (!match || !localDataIsCurrent()) return []
  const partId = match[2]
  const path = base + partId + '.json'
  const part = await shareHistoryRead(historyReads, path, () => resource(path, v2RawLimits.history, { ...scope, partId },
    (value) => check.historyPart(value, pointer, state, cropId, partId, references.filter((ref) => ref[2] === partId))))
  if (!localDataIsCurrent()) return []
  const series = part.lots.find((item) => item.marketId === marketId && sameLot(item, lot))
  if (!series) return []
  const points = new Map(series.points.map(([offset, min, modal, max]) => [offset, { min, modal, max }]))
  return trailingDates(pointer.arrivalDate).map((date, offset): HistoryDay => ({
    date,
    ...(points.get(offset) ?? { min: null, modal: null, max: null }),
  }))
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
