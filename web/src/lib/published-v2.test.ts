// @vitest-environment jsdom
import { readFileSync, readdirSync } from 'node:fs'
import { URL as FileURL } from 'node:url'
import { gzipSync } from 'node:zlib'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { V2District, V2GrossPart, V2Health, V2HistoryPart, V2Manifest, V2State, V2StateHealth } from './contracts'
import { publishedReader, validatedV2CacheName } from './published'
import { v2RawLimits } from './published-v2'

const root = new FileURL('../../../data/fixtures/v2/', import.meta.url)
const release = 'a'.repeat(64)
const successor = 'f'.repeat(64)
const base = `data/v2/r/${release}/`
const latest = 'data/v2/latest.json'
const health = 'data/v2/health.json'
const statePath = base + 'states/mp.json'
const districtPath = base + 'districts/mp-ujjain.json'
const quotePath = base + 'quotes/mp/soybean.json'
const packed = base + 'history/mp/soybean/001.json'
const grossIndex = base + 'gross/mp/index.json'
const gross = base + 'gross/mp/tur/001.json'
const selection = { stateId: 'mp', districtId: 'mp-ujjain', cropId: 'soybean' }

const fixtures = new Map(readdirSync(new FileURL('data/v2/', root), { recursive: true, encoding: 'utf8' })
  .filter((file) => file.endsWith('.json'))
  .map((file) => {
    const path = 'data/v2/' + file
    return [path, readFileSync(new FileURL(path, root), 'utf8')] as const
  }))

function fixture<T>(path: string) {
  return JSON.parse(fixtures.get(path)!) as T
}

let files: Map<string, string>
let copies: Map<string, Response>
let failWrite = false
let offline = false

const fetchFile = vi.fn(async (url: string, options?: RequestInit) => {
  void options
  if (offline) throw new TypeError('Offline')
  const path = new URL(url).pathname.slice('/mandi-pulse/'.length)
  return files.has(path) ? new Response(files.get(path)) : new Response(null, { status: 404 })
})

const put = vi.fn(async (key: string, response: Response) => {
  if (failWrite) throw new DOMException('Full', 'QuotaExceededError')
  copies.set(key, response.clone())
})

const requests = () => fetchFile.mock.calls.map(([url]) => new URL(url).pathname.slice('/mandi-pulse/'.length))
const pointerReads = () => requests().filter((path) => path === latest).length

function nextRelease() {
  for (const [path, json] of fixtures) {
    files.set(path.replaceAll(release, successor), json.replaceAll(release, successor))
  }
}

beforeEach(() => {
  vi.stubEnv('BASE_URL', '/mandi-pulse/')
  files = new Map(fixtures)
  copies = new Map()
  failWrite = false
  offline = false
  fetchFile.mockClear()
  put.mockClear()
  vi.stubGlobal('fetch', fetchFile)
  vi.stubGlobal('caches', {
    match: async (key: string, options: CacheQueryOptions & { cacheName?: string }) => {
      expect(options.cacheName).toBe(validatedV2CacheName)
      return copies.get(key)?.clone()
    },
    open: async (name: string) => {
      expect(name).toBe(validatedV2CacheName)
      return { put, match: async (key: string) => copies.get(key)?.clone() }
    },
  })
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.stubGlobal('fetch', () => { throw new Error('Network access is disabled in unit tests') })
})

it('opens the explicit v2 picker and saves a six-request local comparison', async () => {
  const { openPicker } = await publishedReader('v2')
  const picker = await openPicker()
  const state = await picker.loadState('mp')
  expect(state.crops.length).toBeGreaterThan(10)
  const district = await picker.loadDistrict(state, selection.districtId)
  expect(district.neighbourIds).toEqual(['mp-dewas', 'mp-indore'])
  const { comparison, saved } = await picker.select(selection)
  expect(saved).toBe(false)
  expect(comparison.availableCrops.map(({ id }) => id)).toEqual(['soybean'])
  expect(comparison.candidates.map(({ id }) => id)).toEqual(['mp-dewas-main', 'mp-indore-main', 'mp-ujjain-nearest'])
  expect(comparison.candidates.at(-1)?.feePct).toBeNull()
  const nearest = [...district.routes].sort((a, b) => a.oneWayKm! - b.oneWayKm!)[0]
  expect(nearest?.marketId).toBe('mp-ujjain-nearest')
  expect(comparison.observations.some(({ marketId }) => marketId === nearest?.marketId)).toBe(false)
  expect(comparison.observations.map(({ marketId, modal, arrivalDate, dayStatus }) =>
    [marketId, modal, arrivalDate, dayStatus])).toEqual([
    ['mp-dewas-main', 4200.5, '2026-12-06', 'so_far'],
    ['mp-dewas-main', 4000.25, '2026-12-05', 'final'],
    ['mp-indore-main', 4250.25, '2026-12-06', 'so_far'],
  ])
  expect(comparison.observations[1]).toMatchObject({
    carriedForward: true, dailyOnly: true, source: 'daily', fetchedAt: '2026-12-05T13:00:00Z',
  })
  const paths = requests()
  expect(paths).toEqual([latest, health, base + 'catalogue.json', statePath, districtPath, quotePath])
  expect(paths.some((path) => /\/(gross|history|geography)\//.test(path))).toBe(false)
  expect(fetchFile.mock.calls.slice(0, 2).map(([, opts]) => opts?.cache)).toEqual(['no-store', 'no-store'])
  const gzipBytes = paths.reduce((total, path) => total + gzipSync(fixtures.get(path)!, { level: 6 }).length, 0)
  expect(gzipBytes).toBeLessThanOrEqual(40 * 1024)
  expect(put).toHaveBeenCalledOnce()
})

it('enforces the per-family raw and gzip fixture gates', () => {
  for (const [path, json] of fixtures) {
    const raw = Buffer.byteLength(json)
    const gzip = gzipSync(json, { level: 6 }).length
    if (path.endsWith('/catalogue.json')) {
      expect(raw).toBeLessThanOrEqual(24 * 1024)
      expect(gzip).toBeLessThanOrEqual(6 * 1024)
    } else if (/\/states\/|\/geography\/anchors\.json|\/gross\/[^/]+\/index\.json/.test(path)) {
      expect(raw).toBeLessThanOrEqual(64 * 1024)
      expect(gzip).toBeLessThanOrEqual(14 * 1024)
    } else if (path === health) {
      expect(gzip).toBeLessThanOrEqual(2 * 1024)
    } else if (/\/history\/|\/gross\//.test(path)) {
      expect(gzip).toBeLessThanOrEqual(64 * 1024)
    }
  }
})

function packedState() {
  return JSON.parse(readFileSync(new FileURL('state-index-mp-packed.json', root), 'utf8')) as {
    marketIds: [number, string][]
  }
}

it('reconstructs the compact state index with every picker label and exact market ID online and offline', async () => {
  files.set(statePath, JSON.stringify(packedState()))
  const reader = await publishedReader('v2')
  const result = await reader.loadSelection(selection)
  const expected = fixture<V2State>(statePath)
  expect(result.comparison.state).toEqual({ ...expected, marketIds: [...expected.marketIds].sort() })
  expect(requests()).toEqual([latest, health, base + 'catalogue.json', statePath, districtPath, quotePath])
  offline = true
  await expect(reader.loadSelection(selection)).resolves.toMatchObject({ saved: true, comparison: result.comparison })
})

it('rejects a packed state market ID with a prefix beyond the previous full ID', async () => {
  const state = packedState()
  state.marketIds[1] = [state.marketIds[0]![1].length + 1, 'suffix']
  files.set(statePath, JSON.stringify(state))
  const reader = await publishedReader('v2')
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'invalid', path: statePath })
  expect(requests()).not.toContain(quotePath)
})

it.each([false, true])('revalidates a warm pointer and reopens offline without static Response.json or Web Locks (legacy entry=%s)', async (legacy) => {
  const LegacyResponse = Response
  vi.stubGlobal('Response', class extends Response {})
  Object.defineProperty(Response, 'json', { value: undefined })
  vi.stubGlobal('navigator', Object.create(navigator, { locks: { value: undefined } }))
  const reader = await publishedReader('v2')
  const { comparison, cacheUnavailable } = await reader.loadSelection(selection)
  expect(cacheUnavailable).toBe(false)
  const [key, entry] = [...copies][0]!
  expect(entry.headers.get('content-type')).toBe('application/json')
  expect(entry.headers.get('x-mandi-checked-at')).toBe(String(comparison.entry.checkedAt))
  fetchFile.mockClear()
  const warm = await reader.loadSelection(selection)
  expect(warm.comparison.observations).toEqual(comparison.observations)
  expect(requests()).toEqual([latest, health])
  if (legacy) {
    const current = copies.get(key)!
    copies.set(key, LegacyResponse.json(await current.clone().json(), { headers: current.headers }))
  }
  offline = true
  await expect(reader.loadSelection(selection)).resolves.toMatchObject({ saved: true, comparison: {
    entry: { pointer: { releaseId: release } }, observations: comparison.observations,
  } })
})

it('stops at the district for a crop with no eligible local quote', async () => {
  const reader = await publishedReader('v2')
  const { comparison } = await reader.loadSelection({ ...selection, cropId: 'wheat' })
  expect(comparison.candidates.map(({ id }) => id)).toEqual(['mp-dewas-main'])
  expect(comparison.quoteShard).toBeNull()
  expect(comparison.district.availability[1]?.lastQuoteDate).toBe('2026-11-22')
  expect(requests()).toEqual([latest, health, base + 'catalogue.json', statePath, districtPath])
})

it('rejects a malformed state roster before fetching the district', async () => {
  const reader = await publishedReader('v2')
  const state = fixture<V2State>(statePath)
  files.set(statePath, JSON.stringify({ ...state, marketIds: [...state.marketIds, state.marketIds[0]] }))
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'invalid', path: statePath })
  expect(requests()).not.toContain(districtPath)
  expect(put).not.toHaveBeenCalled()
})

it.each([
  ['wrong release', 'releaseId', successor, districtPath],
  ['wrong state', 'stateId', 'up', districtPath],
  ['wrong district', 'districtId', 'mp-rewa', districtPath],
  ['wrong crop', 'cropId', 'wheat', quotePath],
])('rejects %s in a requested selection shard', async (_, field, value, path) => {
  const reader = await publishedReader('v2')
  files.set(path, JSON.stringify({ ...fixture<Record<string, unknown>>(path), [field]: value }))
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'scope', path })
  expect(pointerReads()).toBe(1)
  expect(put).not.toHaveBeenCalled()
})

it('validates even the far statewide quote before intersecting with the district', async () => {
  const reader = await publishedReader('v2')
  files.set(quotePath, fixtures.get(quotePath)!.replace('mp-rewa-main', 'mp-unknown'))
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'invalid', path: quotePath })
  expect(put).not.toHaveBeenCalled()
})

it('rejects an oversized or unparseable document with a typed error', async () => {
  const reader = await publishedReader('v2')
  files.set(statePath, ' '.repeat(v2RawLimits.state + 1))
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'oversized', path: statePath })
  files.set(statePath, '{')
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'invalid', path: statePath })
})

it('rejects impossible dates, incorrect finalization, and out-of-window receipts', async () => {
  const reader = await publishedReader('v2')
  const manifest = fixture<V2Manifest>(latest)
  const originals = [JSON.stringify({ ...manifest, arrivalDate: '2026-11-31' }),
    fixtures.get(latest)!.replace('2026-12-06T00:50:00Z', '2026-12-05T18:29:59Z'),
    fixtures.get(latest)!.replace('2026-12-06T09:46:00Z', '2026-12-06T24:00:00Z')]
  for (const value of originals) {
    files.set(latest, value)
    await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'invalid', path: latest })
  }
  files.set(latest, fixtures.get(latest)!)
  files.set(quotePath, fixtures.get(quotePath)!.replace('2026-12-05","fetchedAt', '2026-11-22","fetchedAt'))
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'invalid', path: quotePath })
})

it('preserves unknown distance and checks route and district roster consistency', async () => {
  const reader = await publishedReader('v2')
  const network = fixture<V2District>(districtPath)
  const routes = [...network.routes]
  routes[0] = { ...routes[0]!, oneWayKm: null, method: 'unknown', reason: 'Endpoint unavailable' }
  files.set(districtPath, JSON.stringify({ ...network, routes }))
  await expect(reader.loadSelection(selection)).resolves.toMatchObject({ comparison: { district: { routes } } })
  copies.clear()
  files.set(districtPath, JSON.stringify({ ...network, neighbourIds: [...network.neighbourIds, 'up-other'] }))
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'invalid', path: districtPath })
})

it('re-reads a retired pointer once and validates all files in the successor', async () => {
  const reader = await publishedReader('v2')
  fetchFile.mockImplementationOnce(async () => new Response(fixtures.get(latest)))
  files.delete(quotePath)
  nextRelease()
  const recovered = await reader.loadSelection(selection)
  expect(recovered.comparison.entry.pointer.releaseId).toBe(successor)
  expect(recovered.comparison.district.releaseId).toBe(successor)
  expect(recovered.comparison.quoteShard?.releaseId).toBe(successor)
  expect(pointerReads()).toBe(2)
  expect(put).toHaveBeenCalledOnce()
})

it('shares one retirement retry across catalogue and staged selection', async () => {
  const reader = await publishedReader('v2')
  fetchFile.mockImplementationOnce(async () => new Response(fixtures.get(latest)))
  files.delete(base + 'catalogue.json')
  nextRelease()
  const picker = await reader.openPicker()
  files.delete(districtPath.replace(release, successor))
  await expect(picker.select(selection)).rejects.toMatchObject({ code: 'retired' })
  expect(pointerReads()).toBe(2)
})

it('stops after a second retired 404', async () => {
  const reader = await publishedReader('v2')
  files.delete(districtPath)
  await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'retired', path: districtPath })
  expect(pointerReads()).toBe(2)
  expect(put).not.toHaveBeenCalled()
})

it('keeps the old atomic snapshot after a partial new load or failed replacement write', async () => {
  const reader = await publishedReader('v2')
  await reader.loadSelection(selection)
  nextRelease()
  const nextQuote = quotePath.replace(release, successor)
  const nextDoc = files.get(nextQuote)!
  files.delete(nextQuote)
  await expect(reader.loadSelection(selection)).resolves.toMatchObject({
    saved: true, comparison: { entry: { pointer: { releaseId: release } } },
  })
  expect(put).toHaveBeenCalledOnce()
  files.set(nextQuote, nextDoc)
  failWrite = true
  await expect(reader.loadSelection(selection)).resolves.toMatchObject({ saved: false, cacheUnavailable: true,
    comparison: { entry: { pointer: { releaseId: successor } } },
  })
  offline = true
  await expect(reader.loadSelection(selection)).resolves.toMatchObject({
    saved: true, comparison: { entry: { pointer: { releaseId: release } } },
  })
  failWrite = offline = false
  await reader.loadSelection(selection)
  expect(copies.size).toBe(1)
  offline = true
  await expect(reader.loadSelection(selection)).resolves.toMatchObject({
    saved: true, comparison: { entry: { pointer: { releaseId: successor } } },
  })
})

it('does not let an older tab replace a later verified snapshot', async () => {
  const reader = await publishedReader('v2')
  const clock = vi.spyOn(Date, 'now').mockReturnValue(1000)
  const normalFetch = fetchFile.getMockImplementation()!
  let releaseOld!: () => void
  let reachedOld!: () => void
  const oldQuoteReached = new Promise<void>((resolve) => { reachedOld = resolve })
  const delay = new Promise<void>((resolve) => { releaseOld = resolve })
  fetchFile.mockImplementation(async (url, options) => {
    if (url.endsWith(quotePath)) {
      reachedOld()
      await delay
      return new Response(fixtures.get(quotePath))
    }
    return normalFetch(url, options)
  })
  try {
    const older = reader.loadSelection(selection)
    await oldQuoteReached
    nextRelease()
    clock.mockReturnValue(2000)
    await reader.loadSelection(selection)
    releaseOld()
    await older
    offline = true
    await expect(reader.loadSelection(selection)).resolves.toMatchObject({
      saved: true, comparison: { entry: { pointer: { releaseId: successor } } },
    })
  } finally {
    releaseOld()
    fetchFile.mockImplementation(normalFetch)
  }
})

it('keeps a state with no reports selectable and loads its empty health on demand', async () => {
  const reader = await publishedReader('v2')
  const picker = await reader.openPicker()
  expect(picker.entry.catalogue.states.find(({ id }) => id === 'ld')).toMatchObject({ hasComparison: false, hasGross: false })
  const state = await picker.loadState('ld')
  expect(state.districts).toEqual([])
  expect(state.crops).toEqual([])
  await expect(reader.loadGrossIndex(picker.entry, 'ld')).resolves.toBeNull()
  await expect(reader.loadStateHealth(picker.entry, state)).resolves.toMatchObject({ reportingMarkets: 0 })
  expect(requests()).toEqual([latest, health, base + 'catalogue.json', base + 'states/ld.json', base + 'health/ld.json'])
})

it('checks the pointer once on reconnect even when the release has retired', async () => {
  const reader = await publishedReader('v2')
  const online = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  const reconnect = vi.fn(() => reader.loadSelection(selection, { reconnect: true }).catch((error: unknown) => error))
  const stop = reader.watchReconnect(reconnect)
  try {
    files.delete(quotePath)
    online.mockReturnValue(true)
    window.dispatchEvent(new Event('online'))
    window.dispatchEvent(new Event('online'))
    expect(reconnect).toHaveBeenCalledOnce()
    await expect(reconnect.mock.results[0]?.value).resolves.toMatchObject({ code: 'retired' })
    expect(pointerReads()).toBe(1)
  } finally {
    stop()
  }
})

it('reads a gross-only crop online and offline without a district network', async () => {
  const reader = await publishedReader('v2')
  const entry = await reader.loadEntry()
  fetchFile.mockClear()
  const report = await reader.loadGross(entry, 'mp', 'tur')
  expect(report?.document.markets[0]).toMatchObject({ id: 'mp-source-only', districtId: null, reason: 'district_unknown' })
  expect(report?.document.markets.map(({ channel }) => channel)).toEqual(['wholesale', 'other', null])
  expect(report?.observations[0]).toMatchObject({ modal: 6750.25, arrivalDate: '2026-12-05', dayStatus: 'final' })
  expect(requests()).toEqual([base + 'gross/mp/index.json', gross])
  offline = true
  await expect(reader.loadSavedGross('mp', 'tur')).resolves.toMatchObject({
    ...report, saved: true, entry: { pointer: { releaseId: release } },
  })
  await expect(reader.loadGross(entry, 'mp', 'tur')).resolves.toEqual(report)
  expect(requests()).toHaveLength(2)
})

it('reopens a legacy saved MP Tur selection with its original quote dates', async () => {
  const reader = await publishedReader('v2')
  const entry = await reader.loadEntry()
  const report = await reader.loadGross(entry, 'mp', 'tur')
  const key = [...copies.keys()].find((key) => key.includes('/gross-selection/mp/tur/first'))!
  const saved = await copies.get(key)!.json()
  const current = saved.index.crops[0]
  saved.index = { schemaVersion: 2, releaseId: release, stateId: 'mp', crops: [{
    ...current, parts: [{ id: '001', marketIds: ['mp-source-only', 'mp-retail', 'mp-unreviewed'] }],
  }] }
  copies.set(key, new Response(JSON.stringify(saved)))
  fetchFile.mockClear()
  offline = true
  await expect(reader.loadSavedGross('mp', 'tur')).resolves.toMatchObject({
    ...report, saved: true, entry: { pointer: { releaseId: release } },
  })
  expect(requests()).toEqual([])
})

it.each([
  [[], {}],
  [['mp-source-only', 'mp-source-only'], {}],
  [['mp-source-only', '../invalid'], {}],
  [['mp-source-only', 'mp-retail', 'mp-unreviewed'], { marketRefs: [0, 1, 2] }],
])('rejects an invalid legacy gross roster %j', async (marketIds, extra) => {
  const { crops, ...index } = fixture<{ crops: { id: string }[] }>(grossIndex)
  Reflect.deleteProperty(index, 'marketIds')
  files.set(grossIndex, JSON.stringify({ ...index, crops: crops.map((crop) => ({
    ...crop, parts: [{ id: '001', marketIds, ...extra }],
  })) }))
  const reader = await publishedReader('v2')
  const entry = await reader.loadEntry()
  await expect(reader.loadGross(entry, 'mp', 'tur')).rejects.toMatchObject({ code: 'invalid', path: grossIndex })
  expect(requests()).not.toContain(gross)
})

function grossRoster(marketRefs: number[]) {
  const index = fixture<{ crops: { id: string }[] }>(grossIndex)
  files.set(grossIndex, JSON.stringify({
    ...index,
    marketIds: ['mp-retail', 'mp-source-only', 'mp-unreviewed'],
    crops: index.crops.map((crop) => ({ ...crop, parts: [{ id: '001', marketRefs }] })),
  }))
}

it('resolves a part roster through the gross state dictionary before reading or saving rows', async () => {
  grossRoster([0, 1, 2])
  const reader = await publishedReader('v2')
  const report = await reader.loadGross(await reader.loadEntry(), 'mp', 'tur')
  expect(report?.observations.map(({ marketId }) => marketId)).toEqual(['mp-source-only', 'mp-retail', 'mp-unreviewed'])
  offline = true
  await expect(reader.loadSavedGross('mp', 'tur')).resolves.toMatchObject({ ...report, saved: true })
})

it.each([[-1, 1, 2], [0, 1, 3], [0, 1, 1], [0, 1, 1.5]])('rejects an invalid gross dictionary roster %j', async (...refs) => {
  grossRoster(refs)
  const reader = await publishedReader('v2')
  const entry = await reader.loadEntry()
  await expect(reader.loadGross(entry, 'mp', 'tur')).rejects.toMatchObject({ code: 'invalid', path: grossIndex })
  expect(requests()).not.toContain(gross)
  expect(await reader.loadSavedGross('mp', 'tur')).toBeNull()
})

it.each([
  ['scope', { partId: '002' }], ['scope', { stateId: 'up' }], ['scope', { cropId: 'wheat' }],
  ['invalid', { markets: [{ ...fixture<V2GrossPart>(gross).markets[0], id: 'unlisted-market' }] }],
])('rejects mismatched gross parts with %s', async (code, patch) => {
  const reader = await publishedReader('v2')
  const entry = await reader.loadEntry()
  files.set(gross, JSON.stringify({ ...fixture<V2GrossPart>(gross), ...patch }))
  await expect(reader.loadGross(entry, 'mp', 'tur')).rejects.toMatchObject({ code, path: gross })
  expect(put.mock.calls.some(([key]) => key.endsWith('/tur/001.json'))).toBe(false)
  expect(await reader.loadSavedGross('mp', 'tur')).toBeNull()
})

it.each([undefined, 'retail', false])('rejects an absent or invalid gross market channel (%s)', async (channel) => {
  const reader = await publishedReader('v2')
  const entry = await reader.loadEntry()
  const part = fixture<V2GrossPart>(gross)
  files.set(gross, JSON.stringify({ ...part, markets: part.markets.map((market, index) =>
    index === 0 ? { ...market, channel } : market) }))
  await expect(reader.loadGross(entry, 'mp', 'tur')).rejects.toMatchObject({ code: 'invalid', path: gross })
  expect(await reader.loadSavedGross('mp', 'tur')).toBeNull()
})

it('shares a history part for two lots and preserves exact decimals and null gaps', async () => {
  const reader = await publishedReader('v2')
  const { comparison: { entry, state, quoteShard } } = await reader.loadSelection(selection)
  fetchFile.mockClear()
  const read = (variety: string) => reader.loadHistory(entry, state, 'soybean', 'mp-dewas-main', { variety, grade: 'FAQ' }, quoteShard)
  const [yellow, other] = await Promise.all([read('Yellow'), read('Other')])
  expect(requests()).toEqual([packed])
  expect(yellow).toHaveLength(30)
  expect(yellow[0]).toEqual({ date: '2026-11-07', min: null, modal: null, max: null })
  expect(yellow.at(-1)).toEqual({ date: '2026-12-06', min: 4130.25, modal: 4200.5, max: 4288.75 })
  expect(other.at(-2)).toEqual({ date: '2026-12-05', min: 3970, modal: 4000.25, max: 4088 })
  expect(other.at(-1)).toEqual({ date: '2026-12-06', min: null, modal: null, max: null })
  offline = true
  expect(await read('Other')).toEqual(other)
  expect(requests()).toEqual([packed])
})

it('rejects a packed history part that omits an advertised range endpoint', async () => {
  const reader = await publishedReader('v2')
  const { comparison: { entry, state, quoteShard } } = await reader.loadSelection(selection)
  const part = fixture<V2HistoryPart>(packed)
  files.set(packed, JSON.stringify({ ...part, lots: part.lots.slice(0, 2) }))
  await expect(reader.loadHistory(entry, state, 'soybean', 'mp-dewas-main', { variety: 'Yellow', grade: 'FAQ' }, quoteShard))
    .rejects.toMatchObject({ code: 'invalid', path: packed })
  expect(put.mock.calls.some(([key]) => key.endsWith('/soybean/001.json'))).toBe(false)
})

it('loads a history-only directory, release metadata, state health and GPS only on demand', async () => {
  const reader = await publishedReader('v2')
  const { comparison: { entry, state } } = await reader.loadSelection(selection)
  fetchFile.mockClear()
  const days = await reader.loadHistory(entry, state, 'wheat', 'mp-dewas-main', { variety: 'Local', grade: 'FAQ' })
  expect(days[15]).toEqual({ date: '2026-11-22', min: 2300, modal: 2350.25, max: 2390 })
  expect(await reader.loadReleaseManifest(entry)).toEqual(entry.pointer)
  const { status, release: published } = await reader.loadHealth(entry)
  expect(status).toEqual(entry.health)
  expect(published.reportingMarkets).toBe(4)
  expect((await reader.loadStateHealth(entry, state)).exclusions[0]?.reason).toBe('unit_unverified')
  expect((await reader.loadAnchors(entry)).districts).toHaveLength(4)
  expect((await reader.loadPolygons(entry, state))?.features).toHaveLength(1)
  expect(requests()).toEqual([
    base + 'history/mp/wheat/index.json', base + 'history/mp/wheat/001.json',
    base + 'manifest.json', base + 'health.json', base + 'health/mp.json', base + 'geography/anchors.json',
    base + 'geography/polygons/mp.json',
  ])
})

it('reads the dropped surveyed gate count in state health', async () => {
  const path = base + 'health/mp.json'
  files.set(path, JSON.stringify({ ...fixture<V2StateHealth>(path), droppedGates: 1 }))
  const reader = await publishedReader('v2')
  const { comparison: { entry, state } } = await reader.loadSelection(selection)
  await expect(reader.loadStateHealth(entry, state)).resolves.toMatchObject({ droppedGates: 1 })
})

it('uses immutable health when stable health belongs to another release', async () => {
  const reader = await publishedReader('v2')
  const status = fixture<V2Health>(health)
  files.set(health, JSON.stringify({ ...status, lastComplete: { ...status.lastComplete, releaseId: successor } }))
  const { comparison: { entry } } = await reader.loadSelection(selection)
  expect(entry.health).toBeNull()
  expect(requests()).toHaveLength(6)
  await expect(reader.loadHealth(entry)).resolves.toMatchObject({
    status: { lastComplete: { releaseId: release }, dueSlot: { status: 'pending' } },
  })
})

it.each([false, true])('validates statewide rows before excluding crop-ineligible Indore (invalid=%s)', async (invalid) => {
  const reader = await publishedReader('v2')
  const district = fixture<V2District>(districtPath)
  const markets = district.markets.map((market) => market.id === 'mp-indore-main'
    ? { ...market, cropIds: market.cropIds.filter((id) => id !== 'soybean') } : market)
  const availability = district.availability.map((item) => item.cropId === 'soybean'
    ? { ...item, fresh: 1, comparableLots: 0 } : item)
  files.set(districtPath, JSON.stringify({ ...district, markets, availability }))
  if (invalid) {
    files.set(quotePath, fixtures.get(quotePath)!.replace('4250.25', '1'))
    await expect(reader.loadSelection(selection)).rejects.toMatchObject({ code: 'invalid', path: quotePath })
  } else {
    const { comparison } = await reader.loadSelection(selection)
    expect(comparison.observations.map(({ marketId }) => marketId)).toEqual(['mp-dewas-main', 'mp-dewas-main'])
    expect(comparison.quoteShard?.rows.some(([marketId]) => marketId === 'mp-indore-main')).toBe(true)
  }
})

it('restarts the picker when the staged state retires', async () => {
  const reader = await publishedReader('v2')
  const picker = await reader.openPicker()
  nextRelease()
  files.delete(statePath)
  const state = await picker.loadState('mp')
  expect(state.releaseId).toBe(successor)
  expect(picker.entry.pointer.releaseId).toBe(successor)
  expect((await picker.loadDistrict(state, selection.districtId)).releaseId).toBe(successor)
  await expect(picker.select(selection)).resolves.toMatchObject({
    comparison: {
      state: { releaseId: successor }, district: { releaseId: successor }, quoteShard: { releaseId: successor },
    },
  })
  expect(pointerReads()).toBe(2)
  offline = true
  await expect(reader.loadSelection(selection)).resolves.toMatchObject({
    saved: true, comparison: { entry: { pointer: { releaseId: successor } } },
  })
})

it('restarts concurrent staged district reads together and shares the selection retry budget', async () => {
  const reader = await publishedReader('v2')
  const picker = await reader.openPicker()
  const oldState = await picker.loadState('mp')
  nextRelease()
  files.delete(districtPath)
  const districts = await Promise.all([
    picker.loadDistrict(oldState, selection.districtId), picker.loadDistrict(oldState, selection.districtId),
  ])
  expect(districts.map(({ releaseId }) => releaseId)).toEqual([successor, successor])
  expect(picker.entry.catalogue.releaseId).toBe(successor)
  expect((await picker.loadState('mp')).releaseId).toBe(successor)
  expect(requests().filter((path) => path === statePath.replace(release, successor))).toHaveLength(1)
  files.delete(quotePath.replace(release, successor))
  await expect(picker.select(selection)).rejects.toMatchObject({ code: 'retired', path: quotePath.replace(release, successor) })
  expect(pointerReads()).toBe(2)
  expect(put).not.toHaveBeenCalled()
})

it.each([
  ['soybean', 'Yellow', quotePath, packed, 3],
  ['wheat', 'Local', base + 'history/mp/wheat/index.json', base + 'history/mp/wheat/001.json', 2],
] as const)('shares concurrent %s history references and parts', async (crop, variety, reference, part, callers) => {
  const reader = await publishedReader('v2')
  const picker = await reader.openPicker()
  const state = await picker.loadState('mp')
  fetchFile.mockClear()
  const read = () => reader.loadHistory(picker.entry, state, crop, 'mp-dewas-main', { variety, grade: 'FAQ' })
  const results = await Promise.all(Array.from({ length: callers }, read))
  expect(results.map((days) => days.length)).toEqual(Array(callers).fill(30))
  expect(requests()).toEqual([reference, part])
})

it('limits quote and directory reference reads together with history parts to two', async () => {
  const reader = await publishedReader('v2')
  const picker = await reader.openPicker()
  const state = await picker.loadState('mp')
  nextRelease()
  const next = await reader.openPicker()
  const nextState = await next.loadState('mp')
  const normalFetch = fetchFile.getMockImplementation()!
  let active = 0
  let peak = 0
  let releaseFetches!: () => void
  const held = new Promise<void>((resolve) => { releaseFetches = resolve })
  fetchFile.mockImplementation(async (url, options) => {
    peak = Math.max(peak, ++active)
    try {
      await held
      return normalFetch(url, options)
    } finally {
      active--
    }
  })
  try {
    const pending = [
      reader.loadHistory(picker.entry, state, 'soybean', 'mp-dewas-main', { variety: 'Yellow', grade: 'FAQ' }),
      reader.loadHistory(picker.entry, state, 'wheat', 'mp-dewas-main', { variety: 'Local', grade: 'FAQ' }),
      reader.loadHistory(next.entry, nextState, 'soybean', 'mp-dewas-main', { variety: 'Yellow', grade: 'FAQ' }),
    ]
    await vi.waitFor(() => expect(active).toBeGreaterThanOrEqual(2))
    releaseFetches()
    await Promise.all(pending)
    expect(peak).toBe(2)
  } finally {
    releaseFetches()
    fetchFile.mockImplementation(normalFetch)
  }
})
