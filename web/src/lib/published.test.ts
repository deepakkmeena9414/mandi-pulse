// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { firstOpenSelection, loadAboutManifest, loadBundle, loadHealth, publishedReader, reconcileHealth } from './published'
import { legacyDefaultSelection } from './example-costs'
import type { HealthReport } from './contracts'
import { InvalidBundle } from './validate'
import { loadSettings, settingsKey } from './settings'

const selection = { districtId: 'hoshiarpur', cropId: 'radish' }
const prefix = 'data/v1/'
const latest = prefix + 'latest.json'
const { manifest, catalogue, boundaries, rules, markets, routes, quotes } = release
const active = manifest.basePath
const quotePath = `${active}quotes/pb/radish.json`
const complete = {
  schemaVersion: 1, releaseId: manifest.releaseId, qualityReleaseId: manifest.releaseId, coverageReleaseId: manifest.releaseId,
  status: 'ok', attemptedAt: manifest.fetchedAt, sourceUpdatedAt: null, targetDate: manifest.arrivalDate, reason: null,
  receivedRows: 10, expectedRows: 10, nextAttemptAt: '2026-11-30T01:45:00Z',
  lastComplete: { releaseId: manifest.releaseId, arrivalDate: manifest.arrivalDate, fetchedAt: manifest.fetchedAt },
  quality: { raw: 10, screened: 9, excluded: 1, reasons: { modal_below_100: 1 } },
  coverage: [{ stateId: 'pb', cropId: 'radish', markets: 2, groups: 1, matchedQuotes: 2, positiveLocalPairs: 1 }],
  missingDates: ['2026-11-28'],
} satisfies HealthReport & { releaseId: string; qualityReleaseId: string; coverageReleaseId: string }

function stableReport({ releaseId, ...report }: HealthReport & { releaseId: string; qualityReleaseId: string; coverageReleaseId: string }) {
  void releaseId
  return report
}

let files: Map<string, unknown>
let stored: Map<string, Response>
let offline: boolean
const fetchFile = vi.fn(async (url: string) => {
  if (offline) throw new TypeError('Network unavailable')
  const path = new URL(url).pathname.replace(/^\/mandi-pulse\//, '')
  return files.has(path) ? new Response(JSON.stringify(files.get(path))) : new Response(null, { status: 404 })
})

beforeEach(() => {
  vi.stubEnv('BASE_URL', '/mandi-pulse/')
  offline = false
  stored = new Map()
  files = new Map<string, unknown>([
    [latest, manifest], [manifest.cataloguePath, catalogue], [active + catalogue.boundaryPath, boundaries],
    [active + catalogue.rulesPath, rules], [active + 'markets/pb.json', markets.pb],
    [active + 'routes/hoshiarpur.json', routes.hoshiarpur], [quotePath, quotes[0]],
    [active + 'health.json', complete], [prefix + 'health.json', stableReport(complete)],
  ])
  fetchFile.mockClear()
  vi.stubGlobal('fetch', fetchFile)
  vi.stubGlobal('caches', {
    match: async (key: string) => stored.get(key)?.clone(),
    open: async () => ({
      put: async (key: string, value: Response) => { stored.set(key, value.clone()) },
    }),
  })
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.stubGlobal('fetch', () => { throw new Error('Network access is disabled in unit tests') })
})

describe('published v1 bundle', () => {
  it.each([false, true])('reopens a saved pilot selection without static Response.json (legacy entry=%s)', async (legacy) => {
    const LegacyResponse = Response
    vi.stubGlobal('Response', class extends Response {})
    Object.defineProperty(Response, 'json', { value: undefined })
    localStorage.setItem(settingsKey, JSON.stringify({ ...selection, trip: { loadQuintals: 17 } }))
    try {
      const settings = loadSettings()
      const before = await loadBundle(settings)
      expect(before.cacheUnavailable).toBe(false)
      const [key, entry] = [...stored].find(([key]) => key.endsWith('/__saved/selection/hoshiarpur/radish'))!
      expect(entry.headers.get('content-type')).toBe('application/json')
      if (legacy) stored.set(key, LegacyResponse.json(await entry.clone().json()))
      offline = true
      expect(publishedReader()).toBe(publishedReader('v1'))
      await expect(publishedReader().loadBundle(settings)).resolves.toMatchObject({ saved: true, release: before.release })
      expect(settings.trip.loadQuintals).toBe(17)
      expect(fetchFile.mock.calls.every(([url]) => url.includes('/data/v1/'))).toBe(true)
    } finally {
      localStorage.removeItem(settingsKey)
    }
  })


  it('assembles and caches the published default with the original manifest, including offline', async () => {
    files.set(manifest.cataloguePath, { ...catalogue, defaults: selection })
    const initial = await loadBundle(legacyDefaultSelection, undefined, true)
    expect(initial.release.quotes).toEqual([quotes[0]])
    expect(fetchFile.mock.calls.filter(([url]) => url.endsWith('/latest.json'))).toHaveLength(1)
    offline = true
    expect(await loadBundle(legacyDefaultSelection, undefined, true)).toMatchObject({ saved: true, release: initial.release })
    expect(await loadBundle(selection)).toMatchObject({ saved: true, release: initial.release })
  })

  it.each([undefined, { districtId: 'elsewhere', cropId: 'radish' }, { districtId: 'hoshiarpur' }])(
    'falls back gracefully when catalogue defaults are unavailable or unsupported (%j)', (defaults) => {
      expect(firstOpenSelection({ ...catalogue, defaults })).toEqual(selection)
    },
  )
  it('retains the legacy default when the catalogue still supports it', () => {
    expect(firstOpenSelection({ ...catalogue, districts: [{
      ...catalogue.districts[0]!, id: legacyDefaultSelection.districtId,
    }] })).toEqual(legacyDefaultSelection)
  })

  it('accepts a carried price exactly seven days old and preserves it in the offline bundle', async () => {
    const carried = { ...quotes[0]!.quotes[0], carriedForward: true, arrivalDate: '2026-11-22', fetchedAt: '2026-11-22T04:00:00Z' }
    const shard = { ...quotes[0], quotes: [quotes[0]!.quotes[1]], carriedQuotes: [carried] }
    files.set(quotePath, shard)
    await expect(loadBundle(selection)).resolves.toMatchObject({ release: { quotes: [shard] } })
    offline = true
    await expect(loadBundle(selection)).resolves.toMatchObject({ saved: true, release: { quotes: [shard] } })
  })

  it.each(['2026-11-21', '2026-11-29', '2026-11-30', undefined])('rejects carried price date %s', async (arrivalDate) => {
    const carried = { ...quotes[0]!.quotes[0], carriedForward: true, arrivalDate, fetchedAt: '2026-11-22T04:00:00Z' }
    files.set(quotePath, { ...quotes[0], quotes: [], carriedQuotes: [carried] })
    await expect(loadBundle(selection)).rejects.toBeInstanceOf(InvalidBundle)
  })

  it('rejects a dated row in the legacy array and a lot duplicated across arrays', async () => {
    const carried = { ...quotes[0]!.quotes[0], carriedForward: true, arrivalDate: '2026-11-22', fetchedAt: '2026-11-22T04:00:00Z' }
    files.set(quotePath, { ...quotes[0], quotes: [carried] })
    await expect(loadBundle(selection)).rejects.toBeInstanceOf(InvalidBundle)
    files.set(quotePath, { ...quotes[0], carriedQuotes: [carried] })
    await expect(loadBundle(selection)).rejects.toBeInstanceOf(InvalidBundle)
  })
  it('loads a coherent selected bundle from the app base and revalidates the pointer', async () => {
    const { release, saved } = await loadBundle(selection)
    expect(release.quotes).toEqual([quotes[0]])
    expect(release.manifest).toEqual(manifest)
    expect(saved).toBe(false)
    expect(fetchFile.mock.calls[0]?.[0]).toMatch(/\/mandi-pulse\/data\/v1\/latest\.json$/)
  })

  it('loads only neighbourhood comparison shards and reopens them offline', async () => {
    files.set(manifest.cataloguePath, { ...catalogue, districtComparisons: true })
    const districtId = selection.districtId
    const comparison = active + `comparison/${districtId}/`
    const district = catalogue.districts.find(({ id }) => id === districtId)!
    const localIds = [district.id, ...district.neighbourIds]
    const localMarkets = markets.pb!.markets.filter(({ displayDistrictId }) => localIds.includes(displayDistrictId ?? ''))
    const localQuotes = quotes[0]!.quotes.filter(({ marketId }) => localMarkets.some(({ id }) => id === marketId))
    const marketPath = comparison + 'markets.json'
    const marketShard = { ...markets.pb, districtId, markets: localMarkets }
    files.set(marketPath, marketShard)
    files.set(comparison + 'quotes/radish.json', { ...quotes[0], districtId, quotes: localQuotes })
    const initial = await loadBundle(selection)
    expect(initial.release.markets.pb?.markets).toEqual(localMarkets)
    expect(initial.release.quotes[0]?.quotes).toEqual(localQuotes)
    expect(fetchFile.mock.calls.some(([url]) => url.endsWith('markets/pb.json') || url.endsWith('quotes/pb/radish.json'))).toBe(false)
    files.set(marketPath, { ...marketShard, districtId: 'gurdaspur' })
    expect(await loadBundle(selection)).toMatchObject({ saved: true, invalid: true, release: initial.release })
    offline = true
    expect(await loadBundle(selection)).toMatchObject({ saved: true, release: initial.release })
  })

  it.each([
    ['unsupported schema', { ...manifest, schemaVersion: 2 }],
    ['invalid day', { ...manifest, arrivalDate: '2026-11-31' }],
    ['unexpected path', { ...manifest, cataloguePath: '/elsewhere/catalogue.json' }],
  ])('rejects a manifest with %s', async (_, pointer) => {
    files.set(latest, pointer)
    await expect(loadBundle(selection)).rejects.toBeInstanceOf(InvalidBundle)
    expect(fetchFile).toHaveBeenCalledTimes(1)
  })

  it.each([
    [quotePath, { ...quotes[0], releaseId: 'newer' }],
    [quotePath, { ...quotes[0], cropId: 'carrot' }],
    [quotePath, { ...quotes[0], arrivalDate: '2026-11-28' }],
    [quotePath, { ...quotes[0], quotes: [{ ...quotes[0]!.quotes[0], modal: '1200' }] }],
    [quotePath, { ...quotes[0], quotes: [{ ...quotes[0]!.quotes[0], marketId: 'unknown' }] }],
    [active + 'routes/hoshiarpur.json', { ...routes.hoshiarpur, releaseId: 'different' }],
    [manifest.cataloguePath, { ...catalogue, releaseId: 'different' }],
  ])('rejects malformed or mismatched shard at %s', async (path, data) => {
    files.set(path, data)
    await expect(loadBundle(selection)).rejects.toBeInstanceOf(InvalidBundle)
    expect(stored.size).toBe(0)
  })

  it('delivers the validated cached bundle while latest.json is pending and keeps it through an invalid refresh', async () => {
    await loadBundle(selection)
    let finishLatest!: (response: Response) => void
    fetchFile.mockImplementationOnce(() => new Promise((resolve) => { finishLatest = resolve }))
    const showSaved = vi.fn()
    files.set(quotePath, { ...quotes[0], releaseId: 'newer' })
    const refreshing = loadBundle(selection, showSaved)
    try {
      await vi.waitFor(() => expect(showSaved).toHaveBeenCalledWith(expect.objectContaining({
        saved: true, release: expect.objectContaining({ manifest, quotes: [quotes[0]] }),
      })), { timeout: 500 })
    } finally {
      finishLatest(Response.json(manifest))
      expect(await refreshing).toMatchObject({ saved: true, invalid: true, release: { manifest, quotes: [quotes[0]] } })
    }
  })

  it('keeps the whole validated release through a mixed online publish and cold offline reload', async () => {
    await loadBundle(selection)
    files.set(quotePath, { ...quotes[0], releaseId: 'newer', quotes: [] })
    expect(await loadBundle(selection)).toMatchObject({ saved: true, invalid: true, release: { manifest, quotes: [quotes[0]] } })
    offline = true
    expect(await loadBundle(selection)).toMatchObject({ saved: true, release: { manifest, quotes: [quotes[0]] } })
    await expect(loadBundle({ ...selection, cropId: 'carrot' })).rejects.toThrow('Network unavailable')
  })
})

describe('published health', () => {
  it('reuses the freshly validated comparison manifest when checking attempt health', async () => {
    expect(await loadHealth(manifest)).toMatchObject({ manifest, report: { status: 'ok' } })
    expect(fetchFile.mock.calls.map(([url]) => new URL(url).pathname)).toEqual(['/mandi-pulse/data/v1/health.json'])
  })

  it('preserves the current release details and overlays only the independently newer attempt', async () => {
    const other = 'other-release'
    const newer = {
      ...complete, releaseId: other, qualityReleaseId: other, coverageReleaseId: other,
      lastComplete: { ...complete.lastComplete, releaseId: other },
      status: 'partial' as const, reason: 'short_tail', receivedRows: 7,
      targetDate: '2026-11-30', attemptedAt: '2026-11-30T01:46:00Z',
      quality: { raw: 20, screened: 16, excluded: 4, reasons: {} },
    }
    files.set(prefix + 'health.json', stableReport(newer))
    const { report } = await loadHealth()
    expect(report).toMatchObject({
      status: 'partial', receivedRows: 7, lastComplete: complete.lastComplete, quality: complete.quality,
      missingDates: ['2026-11-28', '2026-11-30'],
    })
    offline = true
    expect(await loadHealth()).toMatchObject({ report, saved: true })
  })

  it('preserves a newer cached partial attempt and its retrieval time when stable health returns 503', async () => {
    const partial = {
      ...complete, status: 'partial' as const, reason: 'short_tail', receivedRows: 7,
      attemptedAt: '2026-11-29T12:15:00Z',
    }
    files.set(prefix + 'health.json', stableReport(partial))
    const clock = vi.spyOn(Date, 'now').mockReturnValue(1000)
    const snapshot = await loadHealth()
    expect(snapshot).toMatchObject({ retrievedAt: 1000, report: { status: 'partial' } })
    clock.mockReturnValue(2000)
    fetchFile.mockImplementationOnce(fetchFile.getMockImplementation()!)
    fetchFile.mockResolvedValueOnce(new Response(null, { status: 503 }))
    expect(await loadHealth()).toEqual({ ...snapshot, saved: true })
    offline = true
    expect(await loadHealth()).toEqual({ ...snapshot, saved: true })
  })

  it('ignores attempt fields from an older mismatched report', () => {
    expect(reconcileHealth(manifest, complete, {
      ...complete, targetDate: '2026-11-28', status: 'failed', lastComplete: null,
    })).toEqual(complete)
  })

  it('shows valid first-run attempt health without a pointer', async () => {
    files.delete(latest)
    files.set(prefix + 'health.json', { ...complete, status: 'empty', lastComplete: null, quality: null, coverage: [] })
    expect(await loadHealth()).toMatchObject({ manifest: null, report: { status: 'empty', lastComplete: null } })
  })
})

describe('About release details', () => {
  it('uses a validated Health-only snapshot offline and rejects a mismatched snapshot', async () => {
    expect(await loadHealth()).toMatchObject({ manifest, saved: false })
    const healthKey = [...stored.keys()].find((key) => key.endsWith('/__saved/health'))!
    const snapshot = await stored.get(healthKey)!.clone().json()
    offline = true
    fetchFile.mockClear()
    expect(await loadAboutManifest(true)).toEqual(manifest)
    expect(fetchFile).not.toHaveBeenCalled()

    stored.set(healthKey, Response.json({ ...snapshot, manifest: { ...manifest, arrivalDate: '2026-11-28' } }))
    expect(await loadAboutManifest(true)).toBeNull()
  })

  it('falls back from an invalid comparison manifest to valid saved Health', async () => {
    await loadHealth()
    await loadBundle(selection)
    const key = [...stored.keys()].find((url) => url.endsWith('/__saved/catalogue'))!
    stored.set(key, Response.json({ [latest]: { ...manifest, releaseId: 'invalid' } }))
    expect(await loadAboutManifest(true)).toEqual(manifest)
  })

  it('reads only the public manifest on direct entry and falls back to validated data offline', async () => {
    expect(await loadAboutManifest(false)).toEqual(manifest)
    expect(fetchFile.mock.calls.map(([url]) => new URL(url).pathname)).toEqual(['/mandi-pulse/' + latest])
    expect(stored.size).toBe(0)
    expect(await loadAboutManifest(true)).toBeNull()
    await loadBundle(selection)
    fetchFile.mockClear()
    expect(await loadAboutManifest(true)).toEqual(manifest)
    expect(fetchFile).not.toHaveBeenCalled()
    files.set(latest, { ...manifest, releaseId: 'invalid' })
    expect(await loadAboutManifest(false)).toEqual(manifest)
  })
})
