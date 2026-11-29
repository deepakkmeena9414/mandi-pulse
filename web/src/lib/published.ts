import { trailingDates } from './calendar'
import type { Catalogue, HealthReport, Manifest, ReleaseBundle } from './contracts'
import * as validate from './validate'

const dataBase = 'data/v1/'
const latestPath = `${dataBase}latest.json`
const healthPath = `${dataBase}health.json`
const cacheName = 'mandi-pulse-validated-v1'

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
  try {
    const cache = await caches.open(cacheName)
    await cache.put(appUrl(`__saved/${key}`), Response.json(value))
    return true
  } catch {
    return false
  }
}

async function saved(key: string) {
  const cache = await caches.open(cacheName)
  const response = await cache.match(appUrl(`__saved/${key}`))
  return response ? await response.json() as unknown : null
}

type Read = (path: string) => Promise<unknown>

async function assemble(read: Read, selection: Selection): Promise<ReleaseBundle> {
  const manifest = validate.manifest(await read(latestPath))
  const catalogue = validate.catalogue(await read(manifest.cataloguePath), manifest)
  const selected = supportedSelection(catalogue, selection)
  const base = manifest.basePath
  const [boundaries, rules, selectedShards] = await Promise.all([
    read(base + catalogue.boundaryPath).then((value) => validate.boundaries(value, manifest, catalogue)),
    read(base + catalogue.rulesPath).then((value) => validate.rules(value, manifest)),
    selected && (async () => {
      const { district, crop } = selected
      const [coverage, rawRoutes] = await Promise.all([
        fetchCoverage(manifest, catalogue, district.stateId, crop.id, read),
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

export async function loadBundle(selection: Selection): Promise<{ release: ReleaseBundle; saved: boolean; invalid?: boolean; cacheUnavailable?: boolean }> {
  const key = validate.id(selection.districtId) && validate.id(selection.cropId)
    ? `selection/${selection.districtId}/${selection.cropId}` : 'catalogue'
  const documents: Record<string, unknown> = {}
  try {
    const release = await assemble(async (path) => {
      const value = await request(path, path === latestPath)
      documents[path] = value
      return value
    }, selection)
    const cached = await save(key, documents)
    await save(`catalogue/${release.manifest.releaseId}`, release.catalogue)
    if (key !== 'catalogue') {
      const { manifest, catalogue } = release
      const paths = [latestPath, manifest.cataloguePath, manifest.basePath + catalogue.boundaryPath, manifest.basePath + catalogue.rulesPath]
      await save('catalogue', Object.fromEntries(paths.map((path) => [path, documents[path]])))
    }
    return { release, saved: false, cacheUnavailable: !cached }
  } catch (error) {
    try {
      const documents = await saved(key)
      validate.requireValid(validate.record(documents))
      const release = await assemble(async (path) => documents[path], selection)
      return { release, saved: true, invalid: error instanceof validate.InvalidBundle }
    } catch {
      throw error
    }
  }
}

export async function loadCatalogue(manifest: Manifest) {
  return validatedResource(`catalogue/${manifest.releaseId}`, () => request(manifest.cataloguePath),
    (value) => validate.catalogue(value, manifest))
}

async function fetchCoverage(manifest: Manifest, catalogue: Catalogue, stateId: string, cropId: string, read: Read) {
  const base = manifest.basePath
  const [rawMarkets, rawQuotes] = await Promise.all([
    read(`${base}markets/${stateId}.json`), read(`${base}quotes/${stateId}/${cropId}.json`),
  ])
  const marketShard = validate.markets(rawMarkets, manifest, stateId, catalogue)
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

export async function loadHealth(): Promise<HealthSnapshot> {
  try {
    const [pointer, stable] = await Promise.all([
      request(latestPath, true).then(validate.manifest).catch((error: unknown) => {
        if (error instanceof MissingResource) return null
        throw error
      }),
      request(healthPath, true).then(validate.health).catch(() => null),
    ])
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
    try {
      const copy = await saved('health')
      // Only load copies written after validation and reconciliation completed.
      if (validate.record(copy) && typeof copy.retrievedAt === 'number') {
        const pointer = copy.manifest === null ? null : validate.manifest(copy.manifest)
        const report = validate.health(copy.report)
        validate.requireValid(pointer ? matchesCapture(report, pointer) : report.lastComplete === null)
        return { manifest: pointer, report, retrievedAt: copy.retrievedAt, saved: true }
      }
    } catch {
      throw error
    }
    throw error
  }
}
