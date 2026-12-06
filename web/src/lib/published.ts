import { trailingDates } from './calendar'
import type { Catalogue, HealthReport, Manifest, ReleaseBundle } from './contracts'
import { legacyDefaultSelection } from './example-costs'
import { jsonResponse } from './json-response'
import { localDataIsCurrent } from './local-data'
import * as validate from './validate'
import { loadV2Reader } from './v2-reader'

const dataBase = 'data/v1/'
const latestPath = `${dataBase}latest.json`
const healthPath = `${dataBase}health.json`
export const validatedCacheName = 'mandi-pulse-validated-v1'
export { validatedV2CacheName } from './v2-reader'

export interface Selection {
  cropId: string | null
  districtId: string | null
}

export function supportedSelection(catalogue: Catalogue, selection: Selection) {
  const crop = catalogue.crops.find(({ id }) => id === selection.cropId)
  const district = catalogue.districts.find(({ id, stateId }) =>
    id === selection.districtId && crop?.stateIds.includes(stateId))
  return crop && district ? { crop, district } : null
}

export function firstOpenSelection(catalogue: Catalogue) {
  const { districtId, cropId } = catalogue.defaults ?? {}
  if (typeof districtId === 'string' && typeof cropId === 'string') {
    const selection = { districtId, cropId }
    if (supportedSelection(catalogue, selection)) return selection
  }
  if (!supportedSelection(catalogue, legacyDefaultSelection)) {
    for (const district of catalogue.districts) {
      const crop = catalogue.crops.find(({ stateIds }) => stateIds.includes(district.stateId))
      if (crop) return { districtId: district.id, cropId: crop.id }
    }
  }
  return legacyDefaultSelection
}

function appUrl(path: string) {
  return new URL(import.meta.env.BASE_URL + path, window.location.origin).href
}

class MissingResource extends Error {}

async function request(path: string, stable = false) {
  const response = await fetch(appUrl(path), { cache: stable ? 'no-store' : 'default' })
  if (response.status === 404) throw new MissingResource(path)
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  try {
    return await response.json() as unknown
  } catch {
    throw new validate.InvalidBundle()
  }
}

async function save(key: string, value: unknown) {
  if (!localDataIsCurrent()) return false
  try {
    const cache = await caches.open(validatedCacheName)
    if (!localDataIsCurrent()) return false
    await cache.put(appUrl(`__saved/${key}`), jsonResponse(value))
    return true
  } catch {
    return false
  }
}

async function saved(key: string) {
  if (!localDataIsCurrent()) return null
  const response = await caches.match(appUrl(`__saved/${key}`), { cacheName: validatedCacheName })
  const value = response ? await response.json() as unknown : null
  return localDataIsCurrent() ? value : null
}

export async function loadAboutManifest(offline: boolean): Promise<Manifest | null> {
  if (!offline) {
    try {
      return validate.manifest(await request(latestPath, true))
    } catch { /* Try validated saved data. */ }
  }
  try {
    const documents = await saved('catalogue')
    if (validate.record(documents)) return validate.manifest(documents[latestPath])
  } catch { /* Health can have its own validated manifest. */ }
  return (await readSavedHealth())?.manifest ?? null
}

type Read = (path: string) => Promise<unknown>

async function assemble(read: Read, selection: Selection, useCatalogueDefault: boolean): Promise<ReleaseBundle> {
  const manifest = validate.manifest(await read(latestPath))
  const catalogue = validate.catalogue(await read(manifest.cataloguePath), manifest)
  const selected = supportedSelection(catalogue, useCatalogueDefault ? firstOpenSelection(catalogue) : selection)
  const base = manifest.basePath
  const [boundaries, rules, selectedShards] = await Promise.all([
    read(base + catalogue.boundaryPath).then((value) => validate.boundaries(value, manifest, catalogue)),
    read(base + catalogue.rulesPath).then((value) => validate.rules(value, manifest)),
    selected && (async () => {
      const { district, crop } = selected
      const [coverage, rawRoutes] = await Promise.all([
        fetchCoverage(manifest, catalogue, district.stateId, crop.id, read,
          catalogue.districtComparisons ? district : undefined),
        read(`${base}routes/${district.id}.json`),
      ])
      const { marketShard, quoteShard } = coverage
      const marketIds = new Set(marketShard.markets.map(({ id }) => id))
      const routeShard = validate.routes(rawRoutes, manifest, district.id, marketIds)
      return { markets: { [district.stateId]: marketShard }, quotes: [quoteShard], routes: { [district.id]: routeShard } }
    })(),
  ])
  return { manifest, catalogue, boundaries, rules, markets: {}, routes: {}, quotes: [], ...selectedShards }
}

type BundleSnapshot = { release: ReleaseBundle; saved: boolean; invalid?: boolean; cacheUnavailable?: boolean }

async function readSavedBundle(key: string, selection: Selection, useCatalogueDefault: boolean): Promise<BundleSnapshot | null> {
  try {
    const documents = await saved(key)
    validate.requireValid(validate.record(documents))
    return { release: await assemble(async (path) => documents[path], selection, useCatalogueDefault), saved: true }
  } catch {
    return null
  }
}

export async function loadBundle(selection: Selection, showSaved?: (snapshot: BundleSnapshot) => void, useCatalogueDefault = false): Promise<BundleSnapshot> {
  const selectionKey = validate.id(selection.districtId) && validate.id(selection.cropId)
    ? `selection/${selection.districtId}/${selection.cropId}` : 'catalogue'
  const key = useCatalogueDefault ? 'first-open' : selectionKey
  const readCached = async () => await readSavedBundle(key, selection, useCatalogueDefault)
    ?? (useCatalogueDefault ? readSavedBundle(selectionKey, selection, true) : null)
  const cachedBundle = showSaved ? readCached() : null
  let updated = false
  if (showSaved) {
    void cachedBundle?.then((snapshot) => {
      if (snapshot && !updated) showSaved(snapshot)
    })
  }
  const documents: Record<string, unknown> = {}
  try {
    const release = await assemble(async (path) => {
      const value = await request(path, path === latestPath)
      documents[path] = value
      return value
    }, selection, useCatalogueDefault)
    const cacheWrites = [save(key, documents)]
    if (useCatalogueDefault) {
      const { districtId, cropId } = firstOpenSelection(release.catalogue)
      if (release.routes[districtId]) cacheWrites.push(save(`selection/${districtId}/${cropId}`, documents))
    }
    const cached = (await Promise.all(cacheWrites)).every(Boolean)
    await save(`catalogue/${release.manifest.releaseId}`, release.catalogue)
    if (key !== 'catalogue') {
      const { manifest, catalogue } = release
      const paths = [latestPath, manifest.cataloguePath, manifest.basePath + catalogue.boundaryPath, manifest.basePath + catalogue.rulesPath]
      await save('catalogue', Object.fromEntries(paths.map((path) => [path, documents[path]])))
    }
    updated = true
    return { release, saved: false, cacheUnavailable: !cached }
  } catch (error) {
    const snapshot = await (cachedBundle ?? readCached())
    if (!snapshot) throw error
    return { ...snapshot, invalid: error instanceof validate.InvalidBundle }
  }
}

export async function loadCatalogue(manifest: Manifest) {
  return validatedResource(`catalogue/${manifest.releaseId}`, () => request(manifest.cataloguePath),
    (value) => validate.catalogue(value, manifest))
}

async function fetchCoverage(manifest: Manifest, catalogue: Catalogue, stateId: string, cropId: string, read: Read,
  district?: Catalogue['districts'][number]) {
  const base = manifest.basePath
  const marketPath = district ? `comparison/${district.id}/markets.json` : `markets/${stateId}.json`
  const quotePath = district ? `comparison/${district.id}/quotes/${cropId}.json` : `quotes/${stateId}/${cropId}.json`
  const [rawMarkets, rawQuotes] = await Promise.all([
    read(base + marketPath), read(base + quotePath),
  ])
  const marketShard = validate.markets(rawMarkets, manifest, stateId, catalogue)
  if (district) {
    const localIds = new Set([district.id, ...district.neighbourIds])
    validate.requireValid(validate.record(rawMarkets) && rawMarkets.districtId === district.id &&
      validate.record(rawQuotes) && rawQuotes.districtId === district.id &&
      marketShard.markets.every(({ displayDistrictId }) => displayDistrictId !== null && localIds.has(displayDistrictId)))
  }
  const marketIds = new Set(marketShard.markets.map(({ id }) => id))
  return { marketShard, quoteShard: validate.quotes(rawQuotes, manifest, stateId, cropId, marketIds) }
}

export async function readCoverage(manifest: Manifest, catalogue: Catalogue, stateId: string, cropId: string) {
  validate.requireValid([stateId, cropId].every(validate.id))
  const check = (value: unknown) => {
    validate.requireValid(validate.record(value))
    const marketShard = validate.markets(value.marketShard, manifest, stateId, catalogue)
    const marketIds = new Set(marketShard.markets.map(({ id }) => id))
    return { marketShard, quoteShard: validate.quotes(value.quoteShard, manifest, stateId, cropId, marketIds) }
  }
  return validatedResource(`coverage/${manifest.releaseId}/${stateId}/${cropId}`,
    () => fetchCoverage(manifest, catalogue, stateId, cropId, request), check)
}

async function validatedResource<T>(key: string, fetchValue: () => Promise<unknown>, check: (value: unknown) => T) {
  try {
    const value = await fetchValue()
    const result = check(value)
    await save(key, value)
    return result
  } catch (error) {
    try {
      return check(await saved(key))
    } catch {
      throw error
    }
  }
}

export async function loadHistory(manifest: Manifest, stateId: string, cropId: string, marketId: string) {
  validate.requireValid([stateId, cropId, marketId].every(validate.id))
  const shard = `${stateId}/${cropId}/${marketId}.json`
  return validatedResource(`history/${manifest.releaseId}/${shard}`, () => request(`${manifest.basePath}history/${shard}`),
    (value) => validate.history(value, manifest, stateId, cropId, marketId))
}

function matchesCapture(report: HealthReport, manifest: Manifest) {
  const capture = report.lastComplete
  return capture?.releaseId === manifest.releaseId && capture.arrivalDate === manifest.arrivalDate && capture.fetchedAt === manifest.fetchedAt
}

export function reconcileHealth(manifest: Manifest, complete: HealthReport, stable: HealthReport | null): HealthReport {
  if (stable && matchesCapture(stable, manifest)) return stable
  validate.requireValid(matchesCapture(complete, manifest) && complete.status === 'ok')
  if (!stable || stable.targetDate < complete.targetDate ||
    (stable.targetDate === complete.targetDate && Date.parse(stable.attemptedAt) <= Date.parse(complete.attemptedAt))) return complete

  const { attemptedAt, targetDate, status, reason, expectedRows, receivedRows, sourceUpdatedAt, nextAttemptAt } = stable
  const missingDates = targetDate > manifest.arrivalDate
    ? trailingDates(targetDate).filter((date) => date > manifest.arrivalDate || complete.missingDates.includes(date))
    : complete.missingDates
  return { ...complete, attemptedAt, targetDate, status, reason, expectedRows, receivedRows, sourceUpdatedAt, nextAttemptAt, missingDates }
}

export interface HealthSnapshot {
  report: HealthReport
  manifest: Manifest | null
  retrievedAt: number
  saved: boolean
}

async function readSavedHealth(): Promise<HealthSnapshot | null> {
  try {
    const copy = await saved('health')
    validate.requireValid(validate.record(copy) && typeof copy.retrievedAt === 'number')
    const manifest = copy.manifest === null ? null : validate.manifest(copy.manifest)
    const report = validate.health(copy.report)
    validate.requireValid(manifest ? matchesCapture(report, manifest) : report.lastComplete === null)
    return { manifest, report, retrievedAt: copy.retrievedAt, saved: true }
  } catch {
    return null
  }
}

export async function loadHealth(activeManifest?: Manifest): Promise<HealthSnapshot> {
  try {
    const [pointer, stable] = await Promise.all([
      activeManifest ?? request(latestPath, true).then(validate.manifest).catch((error: unknown) => {
        if (error instanceof MissingResource) return null
        throw error
      }),
      request(healthPath, true).then(validate.health).catch(() => null),
    ])
    if (!stable) {
      const cached = await readSavedHealth()
      if (cached && (pointer ? matchesCapture(cached.report, pointer) : cached.manifest === null)) return cached
    }
    const report = pointer
      ? stable && matchesCapture(stable, pointer) ? stable
        : await request(pointer.basePath + 'health.json').then((value) => {
          validate.requireValid(validate.record(value) && value.releaseId === pointer.releaseId)
          return reconcileHealth(pointer, validate.health(value), stable)
        })
      : stable
    validate.requireValid(report && (pointer || report.lastComplete === null))
    const retrievedAt = Date.now()
    await save('health', { manifest: pointer, report, retrievedAt })
    return { manifest: pointer, report, retrievedAt, saved: false }
  } catch (error) {
    const cached = await readSavedHealth()
    if (cached) return cached
    throw error
  }
}

export type PublishedSchema = 'v1' | 'v2'

/** The pilot route keeps using the v1 API. Consumers must explicitly request v2. */
export function publishedReader(): typeof pilotReader
export function publishedReader(schema: 'v1'): typeof pilotReader
export function publishedReader(schema: 'v2'): Promise<typeof import('./published-v2')>
export function publishedReader(schema: PublishedSchema): typeof pilotReader | Promise<typeof import('./published-v2')>
export function publishedReader(schema: PublishedSchema = 'v1') {
  return schema === 'v2' ? loadV2Reader() : pilotReader
}

const pilotReader = { loadBundle, loadCatalogue, loadHealth, loadHistory, loadAboutManifest, readCoverage }
