import type { HistoryDay, Lot, V2Catalogue, V2GrossIndex, V2HistoryPart, V2Quotes, V2State } from './contracts'
import { trailingDates } from './calendar'
import { localDataIsCurrent } from './local-data'
import { sameLot } from './market-data'
import { validatedV2CacheName as v2CacheName } from './v2-reader'
import { id, record, requireValid } from './published-checks'
import * as check from './validate-v2-details'
import { catalogue, manifest, quotes, releaseManifest, V2LoadError } from './validate-v2'
import {
  assertState, cacheKey, entryFrom, knownState, pointerScope, resource, save, saved, v2RawLimits, verify,
} from './v2-comparison'
import type { V2Entry } from './v2-comparison'

export function loadReleaseManifest(entry: V2Entry) {
  const { pointer } = entry
  return resource(pointer.basePath + 'manifest.json', v2RawLimits.pointer, pointerScope(pointer),
    (value) => releaseManifest(value, pointer))
}

export async function loadHealth(entry: V2Entry) {
  const { pointer } = entry
  const release = await resource(pointer.basePath + 'health.json', v2RawLimits.detail, pointerScope(pointer),
    (value) => check.releaseHealth(value, pointer))
  await save('public-manifest', pointer, entry.checkedAt)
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
  if (!index) return undefined
  const crop = index.crops.find(({ id }) => id === cropId)
  const part = partId === undefined ? crop?.parts[0] : crop?.parts.find(({ id }) => id === partId)
  return part && { id: part.id, marketIds: new Set(part.marketRefs.map((ref) => index.marketIds[ref]!)) }
}

function grossSelectionKey(stateId: string, cropId: string, partId?: string) {
  if (![stateId, cropId, ...(partId === undefined ? [] : [partId])].every(id)) {
    throw new V2LoadError('scope', 'gross')
  }
  const page = partId === undefined ? 'first' : `parts/${partId}`
  return `gross-selection/${stateId}/${cropId}/${page}`
}

async function readGrossPart(entry: V2Entry, index: V2GrossIndex | null, stateId: string, cropId: string,
  partId?: string, cacheOnly = false) {
  const part = grossPartRef(index, cropId, partId)
  if (!part) return null
  const state = knownState(entry, stateId)
  const { pointer } = entry
  const path = `${pointer.basePath}gross/${stateId}/${cropId}/${part.id}.json`
  const scope = { ...pointerScope(pointer), stateId, cropId, partId: part.id }
  const validate = (value: unknown) => check.grossPart(value, pointer, state, cropId, part.id, part.marketIds)
  if (!cacheOnly) return resource(path, v2RawLimits.detail, scope, validate)
  const copy = await saved(`detail/${path}`, v2RawLimits.detail)
  return copy === null ? null : verify(copy, path, scope, validate)
}

export async function loadGross(entry: V2Entry, stateId: string, cropId: string, partId?: string) {
  const key = grossSelectionKey(stateId, cropId, partId)
  const index = await loadGrossIndex(entry, stateId)
  const result = await readGrossPart(entry, index, stateId, cropId, partId)
  if (result) await save(key, { entry, index, document: result.document }, entry.checkedAt)
  return result
}

async function readSavedGross(stateId: string, cropId: string, partId?: string) {
  const key = grossSelectionKey(stateId, cropId, partId)
  const limit = v2RawLimits.pointer + v2RawLimits.catalogue + v2RawLimits.health + v2RawLimits.smallDetail + v2RawLimits.detail + 2048
  const copy = await saved(key, limit)
  try {
    requireValid(record(copy) && record(copy.entry) && typeof copy.entry.checkedAt === 'number' &&
      Number.isSafeInteger(copy.entry.checkedAt) && copy.entry.checkedAt >= 0)
    const pointer = manifest(copy.entry.pointer)
    const entry = entryFrom(pointer, catalogue(copy.entry.catalogue, pointer), copy.entry.health, copy.entry.checkedAt)
    const state = knownState(entry, stateId)
    requireValid(state.hasGross)
    const index = check.grossIndex(copy.index, pointer, stateId)
    const part = grossPartRef(index, cropId, partId)
    requireValid(part)
    return { entry, index, ...check.grossPart(copy.document, pointer, state, cropId, part.id, part.marketIds), saved: true as const }
  } catch {
    return null
  }
}

/** Gross prices can reopen cold offline without a saved district or entry request. */
export async function loadSavedGross(stateId: string, cropId: string, partId?: string,
  scope?: { entry: V2Entry; index: V2GrossIndex }) {
  if (scope && scope.index.stateId === stateId && scope.index.releaseId === scope.entry.pointer.releaseId) {
    const { entry, index } = scope
    const part = await readGrossPart(entry, index, stateId, cropId, partId, true).catch(() => null)
    if (part) return { entry, index, ...part, saved: true as const }
  }
  const matchesRelease = (result: Awaited<ReturnType<typeof readSavedGross>>) =>
    result && (!scope || result.entry.pointer.releaseId === scope.entry.pointer.releaseId)
  const exact = await readSavedGross(stateId, cropId, partId)
  if (matchesRelease(exact)) return exact
  if (partId === undefined) return null
  const first = await readSavedGross(stateId, cropId)
  return matchesRelease(first) && first?.document.partId === partId ? first : null
}

/** Recover the most recently checked saved crop, including downloads made from its page selector. */
export async function loadLastSavedGross(stateId: string, cropId: string) {
  const prefix = cacheKey(grossSelectionKey(stateId, cropId)).slice(0, -'first'.length)
  let latest = await readSavedGross(stateId, cropId)
  try {
    const keys = await (await caches.open(v2CacheName)).keys()
    for (const { url } of keys) {
      if (!url.startsWith(prefix)) continue
      const partId = /^parts\/([a-z0-9_-]+)$/.exec(url.slice(prefix.length))?.[1]
      if (!partId) continue
      const candidate = await readSavedGross(stateId, cropId, partId)
      if (candidate && (!latest || candidate.entry.checkedAt > latest.entry.checkedAt)) latest = candidate
    }
  } catch { /* Storage can be unavailable. */ }
  return localDataIsCurrent() ? latest : null
}

/** List only independently validated saved gross crops in this app's cache. */
export async function listSavedGross() {
  const selections = new Map<string, {
    key: string
    state: V2Catalogue['states'][number]
    crop: V2GrossIndex['crops'][number]
    entry: V2Entry
    index: V2GrossIndex
    partId?: string
  }>()
  if (!localDataIsCurrent()) return []
  try {
    const prefix = cacheKey('gross-selection/')
    const keys = await (await caches.open(v2CacheName)).keys()
    for (const { url } of keys) {
      if (!url.startsWith(prefix)) continue
      const match = /^([a-z0-9_-]+)\/([a-z0-9_-]+)\/(?:first|parts\/([a-z0-9_-]+))$/.exec(url.slice(prefix.length))
      if (!match) continue
      const [, stateId, cropId, partId] = match
      const result = await readSavedGross(stateId!, cropId!, partId)
      if (!result) continue
      const { entry, index } = result
      const key = `${stateId}/${cropId}/${entry.pointer.releaseId}`
      const previous = selections.get(key)
      // Prefer the default page only within its own release.
      selections.set(key, {
        key,
        state: knownState(entry, stateId!),
        crop: index.crops.find(({ id }) => id === cropId)!,
        entry: previous && previous.entry.checkedAt > entry.checkedAt ? previous.entry : entry,
        index, partId: previous && partId ? previous.partId : partId,
      })
    }
  } catch { /* Validated storage can be unavailable. */ }
  return localDataIsCurrent() ? [...selections.values()].sort((a, b) =>
    b.entry.checkedAt - a.entry.checkedAt || b.entry.pointer.fetchedAt.localeCompare(a.entry.pointer.fetchedAt)) : []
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
  if (!state.marketIds.includes(marketId)) throw new V2LoadError('scope', 'history')
  const crop = state.crops.find(({ id }) => id === cropId)
  if (!crop) throw new V2LoadError('scope', 'history')
  const { pointer } = entry
  const scope = { ...pointerScope(pointer), stateId: state.stateId, cropId }
  const base = `${pointer.basePath}history/${state.stateId}/${cropId}/`
  let references: V2Quotes['history'] = []
  if (crop.hasQuotes) {
    const path = `${pointer.basePath}quotes/${state.stateId}/${cropId}.json`
    const validate = (value: unknown) => quotes(value, pointer, state, cropId).document.history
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
