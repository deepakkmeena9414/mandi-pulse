// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { URL as FileURL } from 'node:url'
import { act, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import type { Root } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { App } from './App'
import { en } from './i18n/en'
import { hiComparison } from './i18n/hi-comparison'
import { hiWelcome } from './i18n/hi-welcome'
import { formatters } from './lib/format'
import { loadSettings, saveSettings, settingsKey } from './lib/settings'
import type { V2Anchors, V2Catalogue, V2District, V2GrossIndex, V2GrossPart, V2Health, V2Manifest, V2Quotes, V2ReleaseHealth, V2State, V2StateHealth } from './lib/contracts'

vi.hoisted(() => { vi.stubEnv('MODE', 'national') })

const base = 'data/v2/r/' + 'a'.repeat(64) + '/'
const fixtures = new FileURL('../../data/fixtures/v2/', import.meta.url)
const registry = JSON.parse(readFileSync(new FileURL('../../config/registry/states.json', import.meta.url), 'utf8')) as
  { id: string; names: { en: string; hi: string }; lgdCode: number; kind: 'state' | 'ut' }[]
const selection = { stateId: 'mp', districtId: 'mp-ujjain', cropId: 'soybean' }
const yellowLot = { ...selection, variety: 'Yellow', grade: 'FAQ', confirmed: true }
let root: Root
let host: HTMLDivElement
let files: Map<string, string | null>
let cache: Map<string, Response>
let online: boolean
let getPosition: ReturnType<typeof vi.fn<Geolocation['getCurrentPosition']>>
const fetchFile = vi.fn<typeof fetch>()

function fixture<T>(path: string): T {
  return JSON.parse(readFileSync(new FileURL(path, fixtures), 'utf8')) as T
}
function put(path: string, value: unknown) {
  files.set(path, JSON.stringify(value))
}
function requests() {
  return fetchFile.mock.calls.map(([url]) => decodeURIComponent(String(url)))
}
function button(name: string) {
  const found = [...host.querySelectorAll('button')].find((item) => item.textContent?.trim() === name ||
    item.getAttribute('aria-label') === name || item.firstElementChild?.textContent === name)
  if (!found) throw new Error('Missing button: ' + name)
  return found
}
async function click(name: string) {
  await act(async () => {
    const from = window.location.hash
    button(name).click()
    if (window.location.hash !== from) window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
}
async function until(check: () => void) {
  await vi.waitFor(async () => { await act(async () => {}); check() }, { timeout: 2500, interval: 20 })
}
async function open() {
  await act(async () => root.render(<StrictMode><App /></StrictMode>))
}
async function step(name: string) {
  await until(() => expect(host.querySelector('main h1')?.textContent).toBe(name))
  await until(() => expect(document.activeElement?.textContent).toBe(name))
}
async function enter() {
  await open()
  await step('Your harvest. A fair price.')
  await click(en.next)
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
}
async function pick() {
  await enter()
  await click('Madhya Pradesh')
  await until(() => expect(button('Ujjain')).toBeTruthy())
  await click('Ujjain')
  await until(() => expect(button('Soybean')).toBeTruthy())
}
async function search(value: string) {
  const input = host.querySelector<HTMLInputElement>('input[type=search]')!
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value)
    input.dispatchEvent(new Event('input', { bubbles: true }))
  })
}
async function locate(longitude: number, latitude: number, accuracy: number) {
  await click(en.location)
  const [accept] = getPosition.mock.calls.at(-1)!
  await act(async () => accept({ coords: { longitude, latitude, accuracy }, timestamp: Date.now() } as GeolocationPosition))
}

beforeEach(async () => {
  await Promise.all([import('./components/NationalFlow'), import('./components/GrossPrices')])
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  getPosition = vi.fn<Geolocation['getCurrentPosition']>()
  vi.stubGlobal('fetch', fetchFile)
  online = true
  vi.spyOn(navigator, 'onLine', 'get').mockImplementation(() => online)
  Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { getCurrentPosition: getPosition } })
  files = new Map()
  cache = new Map()
  vi.stubGlobal('caches', {
    match: async (key: string) => cache.get(key)?.clone(),
    open: async () => ({
      keys: async () => [...cache.keys()].map((key) => new Request(key)),
      match: async (key: string) => cache.get(key)?.clone(),
      put: async (key: string, value: Response) => { cache.set(key, value.clone()) },
    }),
  })
  fetchFile.mockReset()
  fetchFile.mockImplementation(async (url) => {
    if (!online) throw new Error('Offline fixture')
    const pathname = new URL(String(url)).pathname
    if (pathname.endsWith('/data/v1/latest.json')) {
      return new Response(readFileSync(new FileURL('../fixtures/published-2026-11-29/data/v1/latest.json', import.meta.url), 'utf8'))
    }
    const path = pathname.split('/data/v2/').at(-1)
    if (!path || !/^[a-z0-9_/.-]+\.json$/.test(path)) throw new Error('Fixtures only')
    const key = 'data/v2/' + path
    try {
      const file = files.has(key) ? files.get(key) : readFileSync(new FileURL(key, fixtures), 'utf8')
      return new Response(file, { status: file ? 200 : 503 })
    } catch {
      return new Response(null, { status: 404 })
    }
  })
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-07T00:00:00Z'))
  localStorage.clear()
  saveSettings({ ...loadSettings(), language: 'en' })
  history.replaceState(null, '', '/')
  host = document.createElement('div')
  document.body.append(host)
  root = createRoot(host)
})
afterEach(async () => {
  await act(async () => root.unmount())
  host.remove()
  vi.useRealTimers()
  vi.restoreAllMocks()
  Reflect.deleteProperty(navigator, 'geolocation')
})

it('offers language, then all 36 states and UTs with no default or location request', async () => {
  const path = base + 'catalogue.json'
  const catalogue = fixture<V2Catalogue>(path)
  put(path, { ...catalogue, states: registry.map((state) => ({
    sourceLabels: [], hasComparison: false, hasGross: false, hasPolygons: false,
    ...catalogue.states.find(({ id }) => id === state.id), id: state.id, kind: state.kind, names: state.names,
    lgdCode: String(state.lgdCode),
  })) })
  await open()
  await step('Your harvest. A fair price.')
  expect(requests()).toEqual([])
  await click(en.next)
  await step(en.chooseState)
  await until(() => expect(host.querySelectorAll('.national-options button')).toHaveLength(36))
  expect(getPosition).not.toHaveBeenCalled()
  expect(loadSettings()).toMatchObject({ districtId: null, cropId: null })
  await click('Lakshadweep')
  await step('Lakshadweep')
  expect(host.textContent).toContain(en.noStateReports)
  expect(host.textContent).toContain('6 Dec')
  expect(button(en.changeState)).toBeTruthy()
})

it.each([false, true])('finishes a theme-only cold visit in English (remount during setup: %s)', async (remount) => {
  localStorage.setItem(settingsKey, JSON.stringify({ theme: 'light' }))
  await open()
  await step('आपकी फसल, आपकी मेहनत का दाम।')
  await click('EnglishEnglish')
  await step('Your harvest. A fair price.')
  await click(en.next)
  await step(en.chooseState)
  if (remount) {
    // Re-enter the setup URL with the same partial preference seed as a new document.
    await act(async () => root.unmount())
    localStorage.setItem(settingsKey, JSON.stringify({ theme: 'light', language: 'en' }))
    root = createRoot(host)
    await open()
    await step(en.chooseState)
  }
  await click('Madhya Pradesh')
  await step(en.chooseDistrict)
  await search('Ujjain')
  await click('Ujjain')
  await step(en.chooseCrop)
  await search('Soybean')
  await click('Soybean')
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  expect(host.querySelector('.welcome')).toBeNull()
  expect(loadSettings()).toMatchObject({ ...selection, nationalLanguageChosen: true, language: 'en' })
})

it('saves a pending national selection without taking the farmer away from Data Health', async () => {
  const read = fetchFile.getMockImplementation()!
  let unblock!: () => void
  const holdQuotes = new Promise<void>((resolve) => { unblock = resolve })
  fetchFile.mockImplementation(async (url, init) => {
    if (String(url).endsWith(quotePath)) await holdQuotes
    return read(url, init)
  })
  await pick()
  await click('Soybean')
  await until(() => expect(requests().some((url) => url.endsWith(quotePath))).toBe(true))
  expect(loadSettings().cropId).toBeNull()

  const data = host.querySelector<HTMLAnchorElement>('.bottom-nav a[href="#/health"]')!
  await act(async () => data.click())
  await step(en.health)
  await act(async () => unblock())
  await until(() => expect(loadSettings()).toMatchObject({ ...selection, nationalLanguageChosen: true }))
  expect(window.location.hash).toBe('#/health')
  expect(host.querySelector('main h1')?.textContent).toBe(en.health)

  await navigate('#/')
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
})

it('continues from first-entry Settings straight to the Hindi state picker', async () => {
  history.replaceState(null, '', '#/settings')
  await open()
  await step(en.chooseLanguage)
  await click('हिन्दीHindi')
  await step(hiWelcome.chooseLanguage)
  expect(loadSettings()).toMatchObject({ language: 'hi' })
  expect(loadSettings().nationalLanguageChosen).toBeUndefined()
  await act(async () => {
    host.querySelector<HTMLAnchorElement>('.language-next')!.click()
  })
  await step('अपना राज्य या केंद्र शासित प्रदेश चुनें')
  expect(loadSettings().nationalLanguageChosen).toBe(true)
})

it('welcomes a new national visitor in Hindi before opening the catalogue', async () => {
  localStorage.clear()
  await open()
  await step('आपकी फसल, आपकी मेहनत का दाम।')
  expect(document.documentElement.lang).toBe('hi-IN')
  expect(requests()).toEqual([])
})

it('previews Hindi on the welcome screen until Continue', async () => {
  await open()
  await step('Your harvest. A fair price.')
  await click('हिन्दीHindi')
  expect(host.querySelector('main h1')?.textContent).toBe('आपकी फसल, आपकी मेहनत का दाम।')
  expect(loadSettings().nationalLanguageChosen).toBeUndefined()
  expect(requests()).toEqual([])
  await click(hiWelcome.next)
  await step('अपना राज्य या केंद्र शासित प्रदेश चुनें')
  expect(loadSettings().nationalLanguageChosen).toBe(true)
})

it('restores a saved selection and shows stale, daily-only, fee unknown and actual fetched time', async () => {
  saveSettings({ ...loadSettings(), ...selection, lot: yellowLot })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  expect(host.querySelector('.national-dates')?.getAttribute('data-stale')).toBe('true')
  expect(host.textContent).toContain('Reports so far · 6 Dec · checked 15:15 IST')
  expect(host.textContent).toContain('Final feed received · 5 Dec')
  expect(host.textContent).toContain(en.dailyOnly)
  expect(host.textContent).toContain(en.nationalFeeUnknown)
  expect(host.textContent).toContain(formatters('en').timestamp('2026-12-06T09:46:00Z'))
  expect(requests().map((url) => url.split('/').at(-1))).toEqual(['latest.json', 'health.json', 'catalogue.json', 'mp.json', 'mp-ujjain.json', 'soybean.json'])
})

it('opens an unanchored district’s verified local price without ranking it', async () => {
  const statePath = base + 'states/mp.json'
  const state = fixture<V2State>(statePath)
  const mustard = state.crops.find(({ id }) => id === 'mustard')!
  const districtId = 'mp-unanchored'
  const marketId = 'mp-unknown-anchor'
  const districtName = 'District without anchor'
  const districtNames = { en: districtName, hi: districtName }
  put(statePath, {
    ...state, marketIds: [...state.marketIds, marketId],
    districts: [...state.districts, { id: districtId, names: districtNames, searchAliases: [districtName] }],
    crops: [state.crops[0], { ...mustard, hasQuotes: true, reportingMarkets: 1 },
      ...state.crops.slice(1).filter(({ id }) => id !== 'mustard')],
  })
  const local = fixture<V2District>(base + 'districts/mp-dewas.json')
  put(base + `districts/${districtId}.json`, {
    ...local, districtId, anchor: null, neighbourIds: [], validatedRoutes: [],
    markets: [{ ...local.markets[0], id: marketId, displayDistrictId: districtId, cropIds: ['mustard'],
      names: { en: 'Unanchored APMC', hi: 'Unanchored APMC' },
      sourceTuple: ['Madhya Pradesh', districtName, 'Unanchored APMC'] }],
    routes: [{ marketId, oneWayKm: null, method: 'unknown', asOf: null, destinationMethod: null,
      source: null, reason: 'origin_anchor_missing' }],
    availability: [{ cropId: 'mustard', lastQuoteDate: '2026-12-06', fresh: 1, carried: 0, comparableLots: 0 }],
  })
  const quotes = fixture<V2Quotes>(quotePath)
  put(base + 'quotes/mp/mustard.json', { ...quotes, cropId: 'mustard', history: [], receipts: [quotes.receipts[0]],
    rows: [[marketId, 'Local', 'FAQ', 6600, 6600, 6600, 0, []]] })
  await enter()
  await click('Madhya Pradesh')
  await until(() => expect(button(districtName)).toBeTruthy())
  await click(districtName)
  await until(() => expect(button('Mustard')).toBeTruthy())
  await click('Mustard')
  await until(() => expect(host.textContent).toContain('Unanchored APMC'))
  expect(host.textContent).toContain('6,600')
  expect(host.querySelector('ol.rank-list, .baseline')).toBeNull()
})

it('retains trip and asks only for the missing crop when saved district resolves', async () => {
  saveSettings({ ...loadSettings(), ...selection, cropId: 'removed-crop',
    trip: { ...loadSettings().trip, loadQuintals: 21 } })
  await open()
  await step(en.chooseCrop)
  expect(host.textContent).toContain('Ujjain')
  expect(loadSettings().trip.loadQuintals).toBe(21)
  await click('Soybean')
  await until(() => expect(loadSettings().cropId).toBe('soybean'))
})

it('limits 250 crops to 20 and searches exact, English and Hindi labels', async () => {
  const path = base + 'states/mp.json'
  const state = fixture<V2State>(path)
  const synthetic = Array.from({ length: 250 - state.crops.length }, (_, index) => ({
    id: `zz-${String(index).padStart(3, '0')}`, names: { en: 'Sample crop ' + index, hi: 'नमूना फ़सल ' + index },
    sourceLabel: 'Raw crop ' + index, searchAliases: [], category: 'pulse', reportingMarkets: 0, hasQuotes: false,
    hasHistoryDirectory: false,
  }))
  put(path, { ...state, crops: [...state.crops, ...synthetic] })
  await pick()
  await step(en.chooseCrop)
  expect(host.querySelectorAll('.national-options button')).toHaveLength(20)
  expect(host.textContent).toContain('Showing 20 of 250')
  expect(host.querySelector('.national-options button')?.textContent).toMatch(/^Soybean/)
  await click(en.showMore)
  expect(host.querySelectorAll('.national-options button')).toHaveLength(40)
  for (const label of ['Sample crop 99', 'नमूना फ़सल 99', 'RAW CROP 99']) {
    await search(label)
    expect(host.querySelectorAll('.national-options button')).toHaveLength(1)
    expect(host.textContent).toContain('Sample crop 99')
  }
  await click(en.clear)
  await click(en.excludedCrops)
  await until(() => expect(host.textContent).toContain(en.excludedUnit))
})

it('uses exactly six data requests for a cold manual Ujjain Soybean comparison', async () => {
  await pick()
  await click('Soybean')
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  expect(requests().map((url) => url.split('/data/v2/').at(-1))).toEqual([
    'latest.json', 'health.json', ...['catalogue.json', 'states/mp.json', 'districts/mp-ujjain.json', 'quotes/mp/soybean.json']
      .map((path) => base.slice('data/v2/'.length) + path),
  ])
})

it.each(['connection transition', 'failed check'] as const)('revalidates a cold picker selection after a %s', async (reason) => {
  await pick()
  if (reason === 'connection transition') {
    online = false
    await act(async () => window.dispatchEvent(new Event('offline')))
    online = true
    await act(async () => window.dispatchEvent(new Event('online')))
  } else {
    files.set(latestPath, null)
    await navigate('#/health')
    await until(() => expect(button(en.retry)).toBeTruthy())
    await navigate('#/')
    await step(en.chooseCrop)
  }
  publishSuccessor()
  fetchFile.mockClear()
  await click('Soybean')
  await until(() => showCapture(successorCapture))
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
  expect(requests()).toContainEqual(expect.stringContaining(successorBase + 'quotes/mp/soybean.json'))
})

it('searches districts by either script and shows dated zero quotes with alternatives', async () => {
  await enter()
  await click('Madhya Pradesh')
  await step(en.chooseDistrict)
  for (const label of ['uJjAiN', 'उज्जैन']) {
    await search(label)
    expect(host.querySelectorAll('.national-options button')).toHaveLength(1)
    expect(button('Ujjain')).toBeTruthy()
  }
  await click('Ujjain')
  await until(() => expect(button('Wheat')).toBeTruthy())
  await click('Wheat')
  await until(() => expect(host.querySelector('.today .state-panel')?.textContent).toContain(en.noQuotes))
  expect(host.textContent).toContain('22 Nov')
  expect(host.textContent).toContain(en.nearbyDistricts)
  expect(requests().map((url) => url.split('/').at(-1)))
    .toEqual(['latest.json', 'health.json', 'catalogue.json', 'mp.json', 'mp-ujjain.json'])
})

it('offers a polygon match and requires confirmation', async () => {
  await enter()
  await locate(75.78, 23.18, 300)
  await step(en.locationConfirm)
  expect(loadSettings().districtId).toBeNull()
  expect(requests().some((url) => url.includes('/anchors.json'))).toBe(false)
  await click('Ujjain')
  await step(en.chooseCrop)
})
it('opens the focused manual list on an ambiguous polygon edge', async () => {
  await enter()
  const polygon = fixture<{features:{geometry:{coordinates:number[][][]}}[]}>(base + 'geography/polygons/mp.json')
  const [longitude, latitude] = polygon.features[0]!.geometry.coordinates[0]![0]!
  await locate(longitude!, latitude!, 30)
  await step(en.chooseState)
  expect(host.textContent).toContain(en.locationEdge)
  expect(requests().some((url) => url.includes('/anchors.json'))).toBe(false)
})

it('offers at most five sorted anchors, requires choice and sends no coordinates in any request', async () => {
  const path = base + 'catalogue.json'
  const catalogue = fixture<V2Catalogue>(path)
  put(path, { ...catalogue, states: catalogue.states.map((state) => ({ ...state, hasPolygons: false })) })
  const anchorFile = base + 'geography/anchors.json'
  const anchors = fixture<V2Anchors>(anchorFile)
  const longitude = 75.781234
  const latitude = 23.181234
  put(anchorFile, { ...anchors, districts: [...Array.from({length: 7}, (_, index) => ({
    stateId: 'mp', districtId: 'test-' + (6 - index), names: { en: 'District ' + (6 - index), hi: 'ज़िला ' + index },
    anchor: [longitude, latitude],
  })), { stateId: 'mp', districtId: 'far', names: { en: 'Far', hi: 'दूर' }, anchor: [1, 1] }] })
  await enter()
  expect(requests().some((url) => url.includes('/geography/'))).toBe(false)
  await locate(longitude, latitude, 1000)
  await step(en.locationNearby)
  expect([...host.querySelectorAll('.national-options button > span')].map(({ textContent }) => textContent))
    .toEqual(['District 0', 'District 1', 'District 2', 'District 3', 'District 4'])
  expect(loadSettings().districtId).toBeNull()
  for (const [url, options] of fetchFile.mock.calls) {
    expect(String(url)).toMatch(/\/data\/v2\/.*\.json$/)
    expect(String(url)).not.toMatch(/75\.781234|23\.181234|\?/)
    expect(options).toEqual({ cache: expect.stringMatching(/^(default|no-store)$/) })
  }
  expect(localStorage.getItem('mandi-pulse.settings.v1')).not.toMatch(/75\.781234|23\.181234/)
  await click(en.locationManual)
  await step(en.chooseState)
})

it.each([[1001, en.locationPoor], [NaN, en.locationPoor], [500, en.locationNone]])(
  'shows the manual list when GPS accuracy or nearby anchors are insufficient (%s)', async (accuracy, reason) => {
    await enter()
    await locate(11, 12, accuracy)
    await until(() => expect(host.textContent).toContain(reason))
    await step(en.chooseState)
  },
)
it.each([[1, en.locationDenied], [3, en.locationTimeout]])('returns to the manual list after geolocation error %s', async (code, reason) => {
  await enter()
  await click(en.location)
  await act(async () => getPosition.mock.calls.at(-1)![1]!({ code } as GeolocationPositionError))
  await until(() => expect(host.textContent).toContain(reason))
  await step(en.chooseState)
})

it('shows a failed shard and retries without discarding the chosen area', async () => {
  await pick()
  const path = base + 'quotes/mp/soybean.json'
  files.set(path, null)
  await click('Soybean')
  await until(() => expect(host.querySelector('main [role=alert]')?.textContent).toContain(en.error))
  files.delete(path)
  await click(en.retry)
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
})

it('renders unknown distance without assuming a nearest mandi', async () => {
  const path = base + 'districts/mp-ujjain.json'
  const district = fixture<V2District>(path)
  put(path, { ...district, routes: district.routes.map((route) => route.marketId === 'mp-dewas-main'
    ? { ...route, oneWayKm: null, method: 'unknown', reason: 'fixture missing distance' } : route) })
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  expect(host.textContent).toContain(en.unknownBaseline)
  expect(host.querySelector('.today .hero-source .baseline')).toBeNull()
})

it('shows cached-as-of with a saved offline selection', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await act(async () => root.unmount())
  root = createRoot(host)
  online = false
  await open()
  await until(() => expect(host.textContent).toContain(en.savedQuotes))
  expect(host.textContent).toContain('Cached as of')
  expect(host.querySelector('.today .hero')).toBeTruthy()
})

const latestPath = 'data/v2/latest.json'
const predecessorCapture = '2026-12-06T09:46:00Z'
const successorCapture = '2026-12-06T10:00:00Z'
const successorBase = base.replace('a'.repeat(64), 'b'.repeat(64))

function delayNext(path: string) {
  const transport = fetchFile.getMockImplementation()!
  let release!: () => void
  const pending = new Promise<void>((resolve) => { release = resolve })
  let waiting = false
  fetchFile.mockImplementation(async (url, init) => {
    if (!waiting && String(url).endsWith(path)) {
      waiting = true
      await pending
    }
    return transport(url, init)
  })
  return {
    started: () => until(() => expect(waiting).toBe(true)),
    finish: () => act(async () => release()),
  }
}

function showCapture(value: string) {
  expect(host.querySelector('.national-dates time')?.getAttribute('datetime')).toBe(value)
}

function publishSuccessor(removedSaved = false) {
  const statePath = 'states/mp.json'
  const districtPath = 'districts/mp-ujjain.json'
  const exclusionsPath = 'health/mp.json'
  const polygonsPath = 'geography/polygons/mp.json'
  const state = fixture<V2State>(base + statePath)
  const soybean = state.crops.find(({ id }) => id === 'soybean')!
  const wheat = state.crops.find(({ id }) => id === 'wheat')!
  const nextCrop = removedSaved ? wheat : {
    ...wheat, id: 'buckwheat', names: { en: 'Buckwheat', hi: 'कुट्टू' }, sourceLabel: 'Buckwheat',
    searchAliases: ['On-farm crop'],
  }
  const index = {
    ...state, crops: [...(removedSaved ? [] : [soybean]), { ...nextCrop, hasQuotes: true, hasHistoryDirectory: false },
      ...state.crops.filter(({ id, category }) => id !== 'soybean' && id !== 'wheat' && category !== 'vegetable')],
    districts: state.districts.map((district) => district.id === selection.districtId
      ? { ...district, names: { ...district.names, en: 'Ujjain district' } } : district),
  }
  const district = fixture<V2District>(base + districtPath)
  const availability = district.availability.find(({ cropId }) => cropId === 'soybean')!
  const quotes = fixture<V2Quotes>(quotePath)
  const health = fixture<V2Health>(stableHealth)
  const releaseHealth = fixture<V2ReleaseHealth>(base + 'health.json')
  const lastComplete = { ...health.lastComplete!, fetchedAt: successorCapture }
  const catalogue = fixture<V2Catalogue>(base + 'catalogue.json')
  promote({
    'catalogue.json': { ...catalogue, states: catalogue.states.map((state) => state.id === 'mp'
      ? { ...state, names: { en: 'Madhya Pradesh (MP)', hi: 'मध्य प्रदेश (म.प्र.)' } } : state) },
    [statePath]: index,
    [districtPath]: { ...district, markets: district.markets.map((market) => ({
      ...market, cropIds: [...market.cropIds.filter((id) => id !== 'wheat' && (!removedSaved || id !== 'soybean')),
        ...(market.cropIds.includes('soybean') ? [nextCrop.id] : [])],
    })), availability: [...(removedSaved ? [] : [availability]), { ...availability, cropId: nextCrop.id }] },
    ...(!removedSaved ? { 'quotes/mp/soybean.json': quotes } : {}),
    [`quotes/mp/${nextCrop.id}.json`]: { ...quotes, cropId: nextCrop.id },
    [polygonsPath]: fixture(base + polygonsPath),
    [exclusionsPath]: { ...fixture<V2StateHealth>(base + exclusionsPath), crops: [],
      exclusions: [{ sourceLabel: 'Egg (updated)', reason: 'unit_unverified', rows: 1 }] },
    'health.json': { ...releaseHealth, lastComplete, reportingMarkets: 3 },
  })
  put(latestPath, { ...JSON.parse(files.get(latestPath)!) as V2Manifest, fetchedAt: successorCapture })
  put(stableHealth, { ...health, lastComplete: { ...lastComplete, releaseId: 'b'.repeat(64) } })
}

async function refreshRace({ removedSaved = false, reconnect = false, hindi = false } = {}) {
  const statePath = 'states/mp.json'
  const state = fixture<V2State>(base + statePath)
  const wheat = state.crops.find(({ id }) => id === 'wheat')!
  const extra = Array.from({ length: 14 }, (_, index) => ({
    ...wheat, id: 'zz-' + index.toString().padStart(2, '0'), category: 'vegetable', reportingMarkets: 0,
    names: { en: 'Sample crop ' + index, hi: 'नमूना फ़सल ' + index }, hasHistoryDirectory: false,
  }))
  put(base + statePath, { ...state, crops: [...state.crops, ...extra] })
  saveSettings({ ...loadSettings(), ...selection, lot: yellowLot,
    ...(hindi ? { language: 'hi', theme: 'dark' } : {}) })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  showCapture(predecessorCapture)

  publishSuccessor(removedSaved)
  const latest = delayNext(latestPath)

  if (reconnect) {
    online = false
    await act(async () => window.dispatchEvent(new Event('offline')))
    online = true
    await act(async () => window.dispatchEvent(new Event('online')))
  } else {
    await act(async () => root.unmount())
    root = createRoot(host)
    await open()
    await until(() => expect(host.textContent).toContain((hindi ? hiComparison : en).savedQuotes))
  }
  await latest.started()
  return latest
}

it('refreshes Today in place with an open trip editor', async () => {
  const latest = await refreshRace()
  await click(en.edit)
  await until(() => expect(host.querySelector('dialog')).toBeTruthy())
  const dialog = host.querySelector('dialog')
  const focus = document.activeElement
  const route = window.location.hash
  showCapture(predecessorCapture)
  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(window.location.hash).toBe(route)
  expect(host.querySelector('dialog')).toBe(dialog)
  expect(document.activeElement).toBe(focus)
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Ujjain district')
})

it('refreshes the Hindi state picker in dark mode without interrupting search', async () => {
  const latest = await refreshRace({ hindi: true })
  await click('उज्जैन, ' + hiComparison.changeArea)
  await step(hiComparison.chooseState)
  const route = window.location.hash
  const input = host.querySelector<HTMLInputElement>('input[type=search]')!
  input.focus()
  await search('मध्य')
  expect(button('मध्य प्रदेश')).toBeTruthy()
  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(window.location.hash).toBe(route)
  expect(host.querySelector('main h1')?.textContent).toBe(hiComparison.chooseState)
  expect(document.activeElement).toBe(input)
  expect(input.value).toBe('मध्य')
  expect(button('मध्य प्रदेश (म.प्र.)')).toBeTruthy()
})

it.each([
  { name: 'focused search', query: 'whea', focus: 'search' },
  { name: 'removed crop', query: 'whea', focus: 'Wheat' },
  { name: 'removed category', query: 'on', focus: 'search', category: 'vegetable' },
  { name: 'removed Show more', query: '', focus: en.showMore },
])('refreshes the crop picker with $name', async ({ query, focus, category }) => {
  const latest = await refreshRace()
  await click('Soybean')
  await step(en.chooseCrop)
  const route = window.location.hash
  const input = host.querySelector<HTMLInputElement>('input[type=search]')!
  const categories = host.querySelector<HTMLSelectElement>('select')!
  if (category) await act(async () => {
    categories.value = category
    categories.dispatchEvent(new Event('change', { bubbles: true }))
  })
  await search(query)
  if (category) {
    expect(categories.value).toBe(category)
    expect(button('Onion')).toBeTruthy()
  }
  const focused = focus === 'search' ? input : button(focus)
  focused.focus()
  showCapture(predecessorCapture)

  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(window.location.hash).toBe(route)
  expect(host.querySelector('main h1')?.textContent).toBe(en.chooseCrop)
  expect(host.querySelector('input[type=search]')).toBe(input)
  expect(input.value).toBe(query)
  expect(document.activeElement).toBe(input)
  if (category) {
    expect(categories.value).toBe('')
    expect(categories.querySelector('option[value=vegetable]')).toBeNull()
  }
  expect(host.querySelector('.national-options')?.textContent).not.toContain('Wheat')
  expect(host.querySelector('.national-options button')?.textContent).not.toContain('Sample crop')
  expect(host.textContent).not.toContain(en.showMore)
  expect(button('Buckwheat').textContent).toContain(en.localCrop)
  fetchFile.mockClear()
  files.set(latestPath, null)
  await click('Buckwheat')
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Buckwheat'))
  expect(requests()).toContainEqual(expect.stringContaining(successorBase + 'quotes/mp/buckwheat.json'))
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(0)
})

it('refreshes the open exclusions panel with the crop picker', async () => {
  const latest = await refreshRace()
  await click('Soybean')
  await step(en.chooseCrop)
  await click(en.excludedCrops)
  await until(() => expect(host.querySelector('.state-panel strong')?.textContent).toBe('Egg'))
  const input = host.querySelectorAll<HTMLInputElement>('input[type=search]')[1]!
  input.focus()
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, 'egg')
    input.dispatchEvent(new Event('input', { bubbles: true }))
  })
  await latest.finish()
  await until(() => showCapture(successorCapture))
  await until(() => expect(host.querySelector('.state-panel strong')?.textContent).toBe('Egg (updated)'))
  expect(document.activeElement).toBe(input)
  expect(input.value).toBe('egg')
})

it.each(['district', 'GPS prompt', 'GPS lookup'] as const)('refreshes during %s and locates using the successor', async (screen) => {
  const latest = await refreshRace({ reconnect: true })
  await click('Soybean')
  await click(en.back)
  await step(en.chooseDistrict)
  const route = window.location.hash
  const input = host.querySelector<HTMLInputElement>('input[type=search]')!
  await search('Ujj')
  input.focus()
  let geography: ReturnType<typeof delayNext> | undefined
  const accept = () => getPosition.mock.calls.at(-1)![0]({
    coords: { longitude: 75.78, latitude: 23.18, accuracy: 100 },
  } as GeolocationPosition)
  if (screen !== 'district') await click(en.location)
  if (screen === 'GPS lookup') {
    geography = delayNext(base + 'geography/polygons/mp.json')
    await act(async () => accept())
    await geography.started()
  }
  showCapture(predecessorCapture)
  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(window.location.hash).toBe(route)
  expect(host.querySelector('main h1')?.textContent).toBe(en.chooseDistrict)
  expect(host.querySelector('input[type=search]')).toBe(input)
  expect(input.value).toBe('Ujj')
  expect(document.activeElement).toBe(input)
  expect(button('Ujjain district')).toBeTruthy()
  if (screen === 'district') await click(en.location)
  expect(getPosition).toHaveBeenCalledTimes(1)
  if (geography) await geography.finish()
  else await act(async () => accept())
  await step(en.locationConfirm)
  expect(button('Ujjain district')).toBeTruthy()
  expect(requests()).toContainEqual(expect.stringContaining(successorBase + 'geography/polygons/mp.json'))
  expect(loadSettings()).toMatchObject(selection)
})

it('refreshes Data Health coverage without changing the route or focus', async () => {
  const latest = await refreshRace()
  await navigate('#/health')
  await step(en.health)
  const count = (n: number) => en.healthMarketCount.replace('{count}', String(n))
  await until(() => expect(host.querySelector('.health')?.textContent).toContain(count(4)))
  showCapture(predecessorCapture)
  const about = host.querySelector<HTMLAnchorElement>('.health a')!
  about.focus()
  const coverage = delayNext(successorBase + 'health.json')
  await latest.finish()
  await coverage.started()
  await until(() => showCapture(successorCapture))
  expect(host.querySelector('.health')?.textContent).not.toContain(count(4))
  await coverage.finish()
  await until(() => expect(host.querySelector('.health')?.textContent).toContain(count(3)))
  expect(window.location.hash).toBe('#/health')
  expect(document.activeElement).toBe(about)
})

it('refreshes the reported-price directory while keeping its search and focus', async () => {
  const latest = await refreshRace({ reconnect: true })
  await navigate('#/reported')
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
  showCapture(predecessorCapture)
  const input = host.querySelector<HTMLInputElement>('input[type=search]')!
  input.focus()
  await search('Madhya')
  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(window.location.hash).toBe('#/reported')
  expect(document.activeElement).toBe(input)
  expect(input.value).toBe('Madhya')
  expect(button('Madhya Pradesh (MP)')).toBeTruthy()
})

it('revalidates a saved fallback before treating a crop selection as live', async () => {
  const latest = await refreshRace({ removedSaved: true })
  await latest.finish()
  await until(() => expect(host.textContent).toContain(en.invalidSaved))
  showCapture(predecessorCapture)
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Soybean')
  await click('Soybean')
  await step(en.chooseCrop)
  await search('Whe')
  const route = window.location.hash
  const validation = delayNext(latestPath)
  fetchFile.mockClear()
  await click('Wheat')
  await validation.started()
  expect(window.location.hash).toBe(route)
  expect(host.querySelector('main h1')?.textContent).toBe(en.chooseCrop)
  showCapture(predecessorCapture)
  expect(host.textContent).toContain(en.savedQuotes)
  expect(loadSettings()).toMatchObject(selection)
  expect(requests()).not.toContainEqual(expect.stringContaining(base + 'quotes/mp/wheat.json'))
  await validation.finish()
  await until(() => showCapture(successorCapture))
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat')
  expect(host.textContent).not.toContain(en.savedQuotes)
  expect(requests()).toContainEqual(expect.stringContaining(successorBase + 'quotes/mp/wheat.json'))
  expect(loadSettings().cropId).toBe('wheat')
})

it('offers the successor choices when reconnect rejects a removed crop', async () => {
  const latest = await refreshRace({ reconnect: true })
  fetchFile.mockClear()
  await click('Soybean')
  await step(en.chooseCrop)
  await click('Wheat')
  expect(host.querySelector('.today')).toBeNull()
  expect(loadSettings()).toMatchObject(selection)
  await latest.finish()
  await until(() => showCapture(successorCapture))
  await step(en.chooseCrop)
  expect(button('Buckwheat')).toBeTruthy()
  expect(host.querySelector('.national-options')?.textContent).not.toContain('Wheat')
  expect(host.textContent).not.toContain(en.retry)
  expect(button(en.backToSaved)).toBeTruthy()
  expect(host.querySelector('.today')).toBeNull()
  expect(loadSettings()).toMatchObject(selection)
  expect([...cache.keys()].some((key) => key.includes('/selection/mp/mp-ujjain/wheat'))).toBe(false)
  expect(requests()).toContainEqual(expect.stringContaining(successorBase + 'states/mp.json'))
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(0)
  await click('Buckwheat')
  await until(() => expect(loadSettings().cropId).toBe('buckwheat'))
})

function removeSuccessorDistrict(districtId: string) {
  const state = fixture<V2State>(base + 'states/mp.json')
  put(successorBase + 'states/mp.json', { ...state, releaseId: 'b'.repeat(64),
    districts: state.districts.filter(({ id }) => id !== districtId) })
}

it('keeps the attempted crop when reconnect removes its origin district', async () => {
  const latest = await refreshRace({ reconnect: true })
  removeSuccessorDistrict('mp-ujjain')
  const district = fixture<V2District>(base + 'districts/mp-dewas.json')
  put(successorBase + 'districts/mp-dewas.json', { ...district, releaseId: 'b'.repeat(64),
    neighbourIds: district.neighbourIds.filter((id) => id !== 'mp-ujjain'),
    markets: district.markets.filter(({ displayDistrictId }) => displayDistrictId !== 'mp-ujjain'),
    routes: district.routes.filter(({ marketId }) => marketId !== 'mp-ujjain-nearest') })
  await click('Soybean')
  await step(en.chooseCrop)
  await click('Wheat')
  await latest.finish()
  await step(en.chooseDistrict)
  expect(loadSettings()).toMatchObject(selection)
  expect(host.querySelector('.national-options')?.textContent).not.toContain('Ujjain')
  await click('Dewas')
  await until(() => expect(loadSettings()).toMatchObject({ ...selection, districtId: 'mp-dewas', cropId: 'wheat' }))
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat')
  showCapture(successorCapture)
})

it('rechecks a nearby-district shortcut and shows the successor picker when that district is gone', async () => {
  const saved = { ...selection, cropId: 'wheat' }
  saveSettings({ ...loadSettings(), ...saved })
  await open()
  await until(() => expect(button('Dewas')).toBeTruthy())
  publishSuccessor()
  removeSuccessorDistrict('mp-dewas')
  const latest = delayNext(latestPath)
  fetchFile.mockClear()
  await click('Dewas')
  await latest.started()
  expect(loadSettings()).toMatchObject(saved)
  await latest.finish()
  await step(en.chooseDistrict)
  expect(host.querySelector('.national-options')?.textContent).not.toContain('Dewas')
  expect(loadSettings()).toMatchObject(saved)
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
  expect(requests()).not.toContainEqual(expect.stringContaining('/districts/mp-dewas.json'))
  showCapture(successorCapture)
})

it.each([false, true])('awaits the Change area check before loading the chosen state (failure: %s)', async (failed) => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  publishSuccessor()
  if (failed) files.set(latestPath, null)
  const latest = delayNext(latestPath)
  fetchFile.mockClear()
  await click('Ujjain, ' + en.changeArea)
  await step(en.chooseState)
  await click('Madhya Pradesh')
  await latest.started()
  expect(host.querySelector('main h1')?.textContent).toBe(en.chooseState)
  await latest.finish()
  await step(en.chooseDistrict)
  expect(button(failed ? 'Ujjain' : 'Ujjain district')).toBeTruthy()
  showCapture(failed ? predecessorCapture : successorCapture)
  expect(host.textContent?.includes('Cached as of')).toBe(failed)
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
})

it('checks the catalogue on Change area without a reconnect', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  publishSuccessor()
  fetchFile.mockClear()
  await click('Ujjain, ' + en.changeArea)
  await step(en.chooseState)
  await until(() => expect(button('Madhya Pradesh (MP)')).toBeTruthy())
  showCapture(successorCapture)
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
})

it('keeps the comparison and its crop picker together when leaving Change area during its check', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  publishSuccessor()
  const latest = delayNext(latestPath)
  await click('Ujjain, ' + en.changeArea)
  await step(en.chooseState)
  await latest.started()
  await click(en.backToSaved)
  await latest.finish()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  showCapture(predecessorCapture)
  await click('Soybean')
  await step(en.chooseCrop)
  showCapture(predecessorCapture)
  expect(button('Wheat')).toBeTruthy()
})

it('opens the saved district list offline without waiting for a cancelled Change area check', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  const latest = delayNext(latestPath)
  await click('Ujjain, ' + en.changeArea)
  await latest.started()
  try {
    await click(en.backToSaved)
    online = false
    await act(async () => window.dispatchEvent(new Event('offline')))
    await click('Ujjain, ' + en.changeArea)
    await step(en.chooseState)
    fetchFile.mockClear()
    await click('Madhya Pradesh')
    await step(en.chooseDistrict)
    expect(button('Ujjain')).toBeTruthy()
    expect(host.textContent).toContain('Cached as of')
    showCapture(predecessorCapture)
    expect(requests()).toEqual([])
  } finally {
    await latest.finish()
  }
})

async function openReportedIndex() {
  history.replaceState(null, '', '/#/reported/mp')
  await open()
  await until(() => expect(button('Tur')).toBeTruthy())
  showCapture(predecessorCapture)
  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  await until(() => expect(host.textContent).toContain('Cached as of'))
}

function giveTurTwoPages() {
  const indexPath = base + 'gross/mp/index.json'
  const index = fixture<V2GrossIndex>(indexPath)
  const tur = index.crops[0]!
  const first = tur.parts[0]!
  const parts = [
    { ...first, marketRefs: first.marketRefs.slice(0, 1) },
    { id: '002', marketRefs: first.marketRefs.slice(1) },
  ]
  put(indexPath, { ...index, crops: [{ ...tur, parts }] })
  const part = fixture<V2GrossPart>(base + 'gross/mp/tur/001.json')
  for (const { id: partId, marketRefs } of parts) {
    const marketIds = new Set(marketRefs.map((ref) => index.marketIds[ref]))
    put(base + 'gross/mp/tur/' + partId + '.json', { ...part, partId,
      markets: part.markets.filter(({ id }) => marketIds.has(id)),
      rows: part.rows.filter(([id]) => marketIds.has(id)) })
  }
}

it('opens the saved second page of Tur offline even when the state index is already loaded', async () => {
  giveTurTwoPages()
  history.replaceState(null, '', '/#/reported/mp/tur/002')
  await open()
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  await click(en.back)
  await until(() => expect(button('Tur')).toBeTruthy())
  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  fetchFile.mockClear()
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  expect(window.location.hash).toBe('#/reported/mp/tur/002')
  expect(host.querySelector('select')?.value).toBe('002')
  expect(host.textContent).toContain('Cached as of')
  expect(requests()).toEqual([])
})

it('resolves an explicit first-page ID from the saved default page in the offline selector', async () => {
  giveTurTwoPages()
  history.replaceState(null, '', '/#/reported/mp')
  await open()
  await until(() => expect(button('Tur')).toBeTruthy())
  await click('Tur')
  await until(() => expect(host.querySelector('select')?.value).toBe('001'))
  expect([...cache.keys()].some((key) => key.endsWith('/gross-selection/mp/tur/first'))).toBe(true)
  expect([...cache.keys()].some((key) => key.endsWith('/gross-selection/mp/tur/parts/001'))).toBe(false)
  const choosePage = (id: string) => act(async () => {
    const selector = host.querySelector('select')!
    selector.value = id
    selector.dispatchEvent(new Event('change', { bubbles: true }))
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
  await choosePage('002')
  await until(() => expect(host.querySelector('select')?.value).toBe('002'))
  await act(async () => root.unmount())
  root = createRoot(host)
  online = false
  fetchFile.mockClear()
  await open()
  await until(() => expect(host.querySelector('select')?.value).toBe('002'))
  await choosePage('001')
  await until(() => expect(host.querySelector('select')?.value).toBe('001'))
  expect(window.location.hash).toBe('#/reported/mp/tur/001')
  expect(host.querySelector('.national-gross article')).toBeTruthy()
  expect(host.textContent).toContain('Cached as of')
  expect(requests()).toEqual([])
})

it('keeps the last validated reported index and its date when the successor index fails', async () => {
  await openReportedIndex()
  publishSuccessor()
  const path = 'gross/mp/index.json'
  files.set(successorBase + path, null)
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(button(en.retry)).toBeTruthy())
  expect(button('Tur')).toBeTruthy()
  showCapture(predecessorCapture)
  expect(host.textContent).toContain('Cached as of')

  const index = fixture<V2GrossIndex>(base + path)
  put(successorBase + path, { ...index, releaseId: 'b'.repeat(64),
    crops: index.crops.map((crop) => ({ ...crop, names: { ...crop.names, en: 'Tur (updated)' } })) })
  await click(en.retry)
  await until(() => expect(button('Tur (updated)')).toBeTruthy())
  showCapture(successorCapture)
  expect(host.textContent).not.toContain('Cached as of')
  expect(host.textContent).not.toContain(en.retry)
})

it('keeps a failed reported index and retry local while Back shows the successor directory', async () => {
  await openReportedIndex()
  publishSuccessor()
  files.set(successorBase + 'gross/mp/index.json', null)
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(button(en.retry)).toBeTruthy())
  showCapture(predecessorCapture)
  files.set(latestPath, null)
  const retry = delayNext(latestPath)
  await click(en.retry)
  await retry.started()
  await retry.finish()
  expect(button(en.retry)).toBeTruthy()
  expect(button('Tur')).toBeTruthy()
  expect(host.textContent).toContain('Cached as of')
  showCapture(predecessorCapture)
  await click(en.back)
  await until(() => expect(button('Madhya Pradesh (MP)')).toBeTruthy())
  showCapture(successorCapture)
  expect(host.textContent).not.toContain(en.retry)
})

it('loads a crop linked by the dated fallback index and keeps the successor catalogue on Back', async () => {
  await openReportedIndex()
  publishSuccessor()
  files.set(successorBase + 'gross/mp/index.json', null)
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(button(en.retry)).toBeTruthy())
  fetchFile.mockClear()
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(predecessorCapture)
  expect(host.textContent).toContain('Cached as of')
  expect(requests()).toEqual([expect.stringContaining(base + 'gross/mp/tur/001.json')])

  await click(en.back)
  await until(() => expect(button('Tur')).toBeTruthy())
  showCapture(predecessorCapture)
  await click(en.back)
  await until(() => expect(button('Madhya Pradesh (MP)')).toBeTruthy())
  showCapture(successorCapture)
})

it('retries the latest release once when a crop linked by a dated fallback is retired', async () => {
  await openReportedIndex()
  publishSuccessor()
  const indexPath = 'gross/mp/index.json'
  const partPath = 'gross/mp/tur/001.json'
  files.set(successorBase + indexPath, null)
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(button(en.retry)).toBeTruthy())
  showCapture(predecessorCapture)

  const transport = fetchFile.getMockImplementation()!
  fetchFile.mockImplementation((url, init) => String(url).endsWith(base + partPath)
    ? Promise.resolve(new Response(null, { status: 404 })) : transport(url, init))
  put(successorBase + indexPath, { ...fixture<V2GrossIndex>(base + indexPath), releaseId: 'b'.repeat(64) })
  put(successorBase + partPath, { ...fixture<V2GrossPart>(base + partPath), releaseId: 'b'.repeat(64) })
  fetchFile.mockClear()
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(successorCapture)
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
  const parts = requests().filter((url) => url.endsWith(partPath))
  expect(parts).toEqual([expect.stringContaining(base + partPath), expect.stringContaining(successorBase + partPath)])
})

it('keeps offline page selection in the displayed release when another release saved page one', async () => {
  history.replaceState(null, '', '/#/reported/mp/tur')
  await open()
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(predecessorCapture)
  await act(async () => root.unmount())
  root = createRoot(host)

  publishSuccessor()
  giveTurTwoPages()
  for (const path of ['gross/mp/index.json', 'gross/mp/tur/002.json']) {
    files.set(successorBase + path, files.get(base + path)!.replaceAll('a'.repeat(64), 'b'.repeat(64)))
  }
  history.replaceState(null, '', '/#/reported/mp/tur/002')
  await open()
  await until(() => expect(host.querySelector('select')?.value).toBe('002'))
  showCapture(successorCapture)
  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  fetchFile.mockClear()
  const choosePage = (id: string) => act(async () => {
    const selector = host.querySelector('select')!
    selector.value = id
    selector.dispatchEvent(new Event('change', { bubbles: true }))
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
  await choosePage('001')
  await until(() => expect(host.textContent).toContain(en.savedPageUnavailable))
  showCapture(successorCapture)
  expect(host.querySelector('select')?.value).toBe('001')
  expect(host.querySelector('.national-gross article')).toBeNull()
  await choosePage('002')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(successorCapture)
  expect(host.querySelector('select')?.value).toBe('002')
  expect(requests()).toEqual([])
})

it('reopens the dated saved crop when the successor download fails from the crop list', async () => {
  history.replaceState(null, '', '/#/reported/mp/tur')
  await open()
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(predecessorCapture)
  await act(async () => root.unmount())
  root = createRoot(host)

  publishSuccessor()
  const indexPath = 'gross/mp/index.json'
  const partPath = 'gross/mp/tur/001.json'
  put(successorBase + indexPath, { ...fixture<V2GrossIndex>(base + indexPath), releaseId: 'b'.repeat(64) })
  files.set(successorBase + partPath, null)
  history.replaceState(null, '', '/#/reported/mp')
  await open()
  await until(() => expect(button('Tur')).toBeTruthy())
  showCapture(successorCapture)
  fetchFile.mockClear()
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(predecessorCapture)
  expect(host.textContent).toContain('Cached as of')
  expect(button(en.retry)).toBeTruthy()
  expect(requests()).toEqual([expect.stringContaining(successorBase + partPath)])

  put(successorBase + partPath, { ...fixture<V2GrossPart>(base + partPath), releaseId: 'b'.repeat(64) })
  await click(en.retry)
  await until(() => showCapture(successorCapture))
  expect(host.textContent).not.toContain('Cached as of')
  expect(host.textContent).not.toContain(en.retry)
})

it('keeps the page selector and its release through a failed reconnect and another disconnect', async () => {
  history.replaceState(null, '', '/#/reported/mp/tur')
  await open()
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(predecessorCapture)
  await act(async () => root.unmount())
  root = createRoot(host)

  publishSuccessor()
  giveTurTwoPages()
  for (const path of ['gross/mp/index.json', 'gross/mp/tur/002.json']) {
    files.set(successorBase + path, files.get(base + path)!.replaceAll('a'.repeat(64), 'b'.repeat(64)))
  }
  const missingPage = successorBase + 'gross/mp/tur/001.json'
  files.set(missingPage, null)
  history.replaceState(null, '', '/#/reported/mp/tur/002')
  await open()
  await until(() => expect(host.querySelector('select')?.value).toBe('002'))

  const choosePage = (id: string) => act(async () => {
    const selector = host.querySelector('select')!
    selector.value = id
    selector.dispatchEvent(new Event('change', { bubbles: true }))
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  await choosePage('001')
  await until(() => expect(host.textContent).toContain(en.savedPageUnavailable))
  showCapture(successorCapture)
  const selector = host.querySelector('select')!

  fetchFile.mockClear()
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(button(en.retry)).toBeTruthy())
  expect(requests()).toContainEqual(expect.stringContaining(missingPage))
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
  expect(host.querySelector('select')).toBe(selector)
  expect(selector.value).toBe('001')
  expect(host.querySelector('.national-gross article')).toBeNull()
  showCapture(successorCapture)

  fetchFile.mockClear()
  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  await until(() => expect(host.textContent).toContain(en.savedPageUnavailable))
  expect(host.querySelector('select')).toBe(selector)
  expect(host.querySelector('.national-gross article')).toBeNull()
  showCapture(successorCapture)
  await choosePage('002')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(successorCapture)
  expect(requests()).toEqual([])
})

it('checks once on Back after a failed Retry and picks up the rolled-back catalogue', async () => {
  await openReportedIndex()
  publishSuccessor()
  files.set(successorBase + 'gross/mp/index.json', null)
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(button(en.retry)).toBeTruthy())
  files.set(latestPath, null)
  const retry = delayNext(latestPath)
  await click(en.retry)
  await retry.started()
  await retry.finish()
  expect(button(en.retry)).toBeTruthy()

  files.delete(latestPath)
  files.delete(stableHealth)
  fetchFile.mockClear()
  await click(en.back)
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
  showCapture(predecessorCapture)
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
})

it('allows one automatic pointer follow-up after a failed Retry during an ongoing outage', async () => {
  await openReportedIndex()
  publishSuccessor()
  files.set(successorBase + 'gross/mp/index.json', null)
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(button(en.retry)).toBeTruthy())
  files.set(latestPath, null)
  const retry = delayNext(latestPath)
  await click(en.retry)
  await retry.started()
  await retry.finish()
  expect(button(en.retry)).toBeTruthy()

  fetchFile.mockClear()
  await click(en.back)
  await until(() => expect(button('Madhya Pradesh (MP)')).toBeTruthy())
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
  files.delete(successorBase + 'gross/mp/index.json')
  await click('Madhya Pradesh (MP)')
  await until(() => expect(button('Tur')).toBeTruthy())
  showCapture(predecessorCapture)
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
  expect(requests().filter((url) => url.endsWith(stableHealth))).toHaveLength(1)
  await click(en.retry)
  await until(() => expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(2))
})

it('omits the comparison capture header from an offline directory with a different saved release', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await navigate('#/reported/mp')
  await until(() => expect(button('Tur')).toBeTruthy())
  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  publishSuccessor()
  for (const path of ['gross/mp/index.json', 'gross/mp/tur/001.json']) {
    put(successorBase + path, { ...fixture<object>(base + path), releaseId: 'b'.repeat(64) })
  }
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => showCapture(successorCapture))
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  await click(en.back)
  await until(() => expect(button('Tur')).toBeTruthy())
  showCapture(successorCapture)

  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  await until(() => expect(host.querySelector('.national-dates')).toBeNull())
  expect(button('Tur')).toBeTruthy()
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(successorCapture)
  expect(host.textContent).toContain('Cached as of')
})

it('consumes a successful reported index retry before loading the selected crop', async () => {
  await openReportedIndex()
  publishSuccessor()
  const indexPath = 'gross/mp/index.json'
  const partPath = 'gross/mp/tur/001.json'
  files.set(successorBase + indexPath, null)
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(button(en.retry)).toBeTruthy())
  put(successorBase + indexPath, { ...fixture<V2GrossIndex>(base + indexPath), releaseId: 'b'.repeat(64) })
  put(successorBase + partPath, { ...fixture<V2GrossPart>(base + partPath), releaseId: 'b'.repeat(64) })
  fetchFile.mockClear()
  await click(en.retry)
  await until(() => showCapture(successorCapture))
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)

  fetchFile.mockClear()
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  expect(requests().filter((url) => url.includes('/data/v2/'))).toEqual([
    expect.stringContaining(successorBase + partPath),
  ])
})

it('focuses the heading when a refresh removes the reported crop picker', async () => {
  await openReportedIndex()
  const search = host.querySelector<HTMLInputElement>('input[type=search]')!
  search.focus()
  publishSuccessor()
  const path = successorBase + 'catalogue.json'
  const catalogue = JSON.parse(files.get(path)!) as V2Catalogue
  put(path, { ...catalogue, states: catalogue.states.map((state) => state.id === 'mp'
    ? { ...state, hasGross: false } : state) })
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await until(() => expect(host.textContent).toContain(en.noStateReports))
  showCapture(successorCapture)
  expect(search.isConnected).toBe(false)
  expect(document.activeElement).toBe(host.querySelector('main h1'))
})

it('browses dated reported prices while the latest pointer returns 503', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await act(async () => root.unmount())
  root = createRoot(host)
  files.set(latestPath, null)
  await open()
  await until(() => expect(host.textContent).toContain(en.savedQuotes))
  fetchFile.mockClear()
  await navigate('#/reported')
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
  expect(requests()).toContainEqual(expect.stringContaining(latestPath))
  showCapture(predecessorCapture)
  expect(host.textContent).toContain('Cached as of')
  await click('Madhya Pradesh')
  await until(() => expect(button('Tur')).toBeTruthy())
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(predecessorCapture)
  expect(host.textContent).toContain('Cached as of')
  expect(host.querySelector('main [role=alert]')).toBeNull()
})

it('uses last-good geography after a reconnect pointer failure', async () => {
  const latest = await refreshRace({ reconnect: true })
  files.set(latestPath, null)
  await latest.finish()
  await until(() => expect(host.textContent).toContain(en.savedQuotes))
  await click('Soybean')
  await click(en.back)
  await step(en.chooseDistrict)
  fetchFile.mockClear()
  await locate(75.78, 23.18, 100)
  await step(en.locationConfirm)
  expect(button('Ujjain')).toBeTruthy()
  showCapture(predecessorCapture)
  expect(host.textContent).toContain('Cached as of')
  expect(requests()).toContainEqual(expect.stringContaining(base + 'geography/polygons/mp.json'))
  expect(requests()).not.toContainEqual(expect.stringContaining(latestPath))
})

it('focuses the location retry when the focused shortlist is invalidated', async () => {
  const latest = await refreshRace({ reconnect: true })
  await click('Soybean')
  await click(en.back)
  await step(en.chooseDistrict)
  await locate(75.78, 23.18, 100)
  await step(en.locationConfirm)
  button('Ujjain').focus()
  const route = window.location.hash
  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(document.activeElement).toBe(button(en.location))
  expect(window.location.hash).toBe(route)
})

it('focuses the shortlist heading after a successful keyboard location retry', async () => {
  const latest = await refreshRace({ reconnect: true })
  await click('Soybean')
  await click(en.back)
  await step(en.chooseDistrict)
  await locate(75.78, 23.18, 100)
  await step(en.locationConfirm)
  button('Ujjain').focus()
  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(document.activeElement).toBe(button(en.location))
  await locate(75.78, 23.18, 100)
  await step(en.locationConfirm)
  expect(button('Ujjain district')).toBeTruthy()
})

it('keeps keyboard focus on the Excluded crops disclosure', async () => {
  await pick()
  const trigger = button(en.excludedCrops)
  trigger.focus()
  await act(async () => trigger.click())
  await until(() => expect(host.querySelector('.state-panel strong')?.textContent).toBe('Egg'))
  expect(trigger.getAttribute('aria-expanded')).toBe('true')
  expect(document.activeElement).toBe(trigger)
})

it('restores focus to the disclosure after a successful exclusions retry', async () => {
  const path = base + 'health/mp.json'
  files.set(path, null)
  await pick()
  await click(en.excludedCrops)
  await until(() => expect(button(en.retry)).toBeTruthy())
  button(en.retry).focus()
  files.delete(path)
  await click(en.retry)
  await until(() => expect(host.querySelector('.state-panel strong')?.textContent).toBe('Egg'))
  expect(document.activeElement).toBe(button(en.excludedCrops))
})

it('marks the stable status as saved and offers Retry when only stable health fails', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  files.set(stableHealth, null)
  await navigate('#/health')
  await until(() => expect(button(en.retry)).toBeTruthy())
  const health = host.querySelector('.health')!
  expect(health.textContent).toContain(en.cachedReport)
  expect(health.textContent).not.toContain(en.healthLast)
  expect(health.querySelector('time[datetime="2026-12-06T09:30:00Z"]')).toBeTruthy()
  expect(health.textContent).toContain(en.healthMarketCount.replace('{count}', '4'))
  files.delete(stableHealth)
  await click(en.retry)
  await until(() => expect(health.textContent).toContain(en.healthLast))
  expect(health.textContent).not.toContain(en.cachedReport)
  expect(health.querySelector('[role=alert]')).toBeNull()
})

it.each([false, true])('rechecks direct Reported prices on reconnect (pointer fails: %s)', async (failed) => {
  history.replaceState(null, '', '/#/reported')
  await open()
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  await until(() => expect(host.textContent).toContain('Cached as of'))
  publishSuccessor()
  if (failed) files.set(latestPath, null)
  const latest = delayNext(latestPath)
  fetchFile.mockClear()
  online = true
  await act(async () => window.dispatchEvent(new Event('online')))
  await latest.started()
  await latest.finish()
  await until(() => {
    showCapture(failed ? predecessorCapture : successorCapture)
    expect(host.textContent?.includes('Cached as of')).toBe(failed)
    expect(button(failed ? 'Madhya Pradesh' : 'Madhya Pradesh (MP)')).toBeTruthy()
  })
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
})

it('keeps Data Health Retry focused while the successor health shard fails', async () => {
  const latest = await refreshRace()
  files.set(base + 'health.json', null)
  files.set(successorBase + 'health.json', null)
  await navigate('#/health')
  await step(en.health)
  await until(() => expect(button(en.retry)).toBeTruthy())
  const retry = button(en.retry)
  retry.focus()
  const coverage = delayNext(successorBase + 'health.json')
  await latest.finish()
  await coverage.started()
  await until(() => showCapture(successorCapture))
  expect(document.activeElement).toBe(retry)
  expect(host.querySelector('.health')?.textContent).not.toContain(en.healthMarketCount.replace('{count}', '4'))
  await coverage.finish()
  await until(() => expect(host.querySelector('.health [role=alert]')).toBeTruthy())
  expect(document.activeElement).toBe(button(en.retry))
})

it.each(['committing', 'browsing'] as const)('preserves the main offline journey for %s', async (rule) => {
  giveWheatQuotes()
  saveSettings({ ...loadSettings(), ...selection, cropId: 'wheat' })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await click('Wheat')
  await step(en.chooseCrop)
  await click('Soybean')
  await until(() => expect(loadSettings()).toMatchObject(selection))
  await navigate('#/reported/mp/tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  await navigate('#/health')
  await until(() => expect(host.querySelector('.health')?.textContent).toContain(en.healthMarketCount.replace('{count}', '4')))
  await navigate('#/')
  await click('Soybean')
  await click(en.back)
  await locate(75.78, 23.18, 100)
  await step(en.locationConfirm)
  await click(en.backToSaved)

  await act(async () => root.unmount())
  root = createRoot(host)
  online = false
  await open()
  await until(() => expect(host.textContent).toContain(en.savedQuotes))
  showCapture(predecessorCapture)
  await navigate('#/reported')
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
  await click('Madhya Pradesh')
  await until(() => expect(button('Tur')).toBeTruthy())
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  expect(host.textContent).toContain('Cached as of')
  showCapture(predecessorCapture)
  await navigate('#/')
  await click('Soybean')
  await click(en.back)
  await step(en.chooseDistrict)
  await locate(75.78, 23.18, 100)
  await step(en.locationConfirm)
  expect(host.textContent).toContain('Cached as of')
  await click('Ujjain')
  await step(en.chooseCrop)
  expect(host.querySelector('main [role=alert]')).toBeNull()
  expect(button('Wheat')).toBeTruthy()
  showCapture(predecessorCapture)
  if (rule === 'committing') {
    await click('Wheat')
    await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat'))
    expect(host.textContent).toContain(en.savedQuotes)
    expect(loadSettings()).toMatchObject(selection)
  } else {
    await navigate('#/health')
    await until(() => expect(host.querySelector('.health')?.textContent).toContain(en.cachedReport))
    expect(host.querySelector('.health [role=alert]')).toBeNull()
    showCapture(predecessorCapture)
  }
})

function giveWheatQuotes() {
  const districtPath = base + 'districts/mp-ujjain.json'
  const district = fixture<V2District>(districtPath)
  const soybean = district.availability.find(({ cropId }) => cropId === 'soybean')!
  put(districtPath, {
    ...district,
    markets: district.markets.map((market) => market.cropIds.includes('soybean')
      ? { ...market, cropIds: [...new Set([...market.cropIds, 'wheat'])] } : market),
    availability: [...district.availability.filter(({ cropId }) => cropId !== 'wheat'), { ...soybean, cropId: 'wheat' }],
  })
  const statePath = base + 'states/mp.json'
  const state = fixture<V2State>(statePath)
  put(statePath, { ...state, crops: state.crops.map((crop) => crop.id === 'wheat' ? { ...crop, hasQuotes: true, hasHistoryDirectory: false } : crop) })
  put(base + 'quotes/mp/wheat.json', { ...fixture<V2Quotes>(quotePath), cropId: 'wheat' })
}

it('reopens the current and another downloaded crop from the offline crop picker', async () => {
  giveWheatQuotes()
  saveSettings({ ...loadSettings(), ...selection, cropId: 'wheat' })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await click('Wheat')
  await step(en.chooseCrop)
  await click('Soybean')
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Soybean'))

  await act(async () => root.unmount())
  root = createRoot(host)
  online = false
  await open()
  await until(() => expect(host.textContent).toContain(en.savedQuotes))
  const heading = host.querySelector('.hero h2')?.textContent
  expect(heading).toBeTruthy()
  fetchFile.mockClear()
  await click('Soybean')
  await step(en.chooseCrop)
  await click('Soybean')
  await until(() => expect(host.querySelector('.hero h2')?.textContent).toBe(heading))
  expect(fetchFile).not.toHaveBeenCalled()

  await click('Soybean')
  await step(en.chooseCrop)
  await click('Wheat')
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat'))
  expect(host.querySelector('.today .hero')).toBeTruthy()
  expect(host.textContent).toContain(en.savedQuotes)
  expect(host.textContent).not.toContain(en.noSavedPrices)
  expect(loadSettings().cropId).toBe('soybean')
})

it.each(['nominatim', undefined] as const)('shows the national compact map only with OSM anchor attribution (%s)', async (anchorSource) => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query === '(min-width: 880px)', addEventListener() {}, removeEventListener() {},
  }))
  vi.stubGlobal('IntersectionObserver', undefined)
  vi.spyOn(HTMLElement.prototype, 'getClientRects').mockReturnValue([{ width: 500, height: 320 }] as unknown as DOMRectList)
  const path = base + 'districts/mp-ujjain.json'
  const district = fixture<V2District>(path)
  put(path, { ...district, anchorSource, markets: district.markets.map((market) => market.id === 'mp-dewas-main'
    ? { ...market, gate: [76.05, 22.96], verifiedOn: '2026-12-05' } : market) })
  saveSettings({ ...loadSettings(), ...selection, lot: yellowLot })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  if (anchorSource) {
    await until(() => expect(host.querySelector('.compact-map-link + .map-attribution')).toBeTruthy())
    const link = host.querySelector<HTMLAnchorElement>('.compact-map-link + .map-attribution')
    expect(link?.href).toBe('https://www.openstreetmap.org/copyright')
    expect(link?.textContent).toContain('© OpenStreetMap contributors')
  } else {
    expect(host.querySelector('.compact-map')).toBeNull()
  }
})

it('shows an offline empty state without a saved selection', async () => {
  online = false
  saveSettings({ ...loadSettings(), nationalLanguageChosen: true })
  await open()
  await until(() => expect(host.querySelector('main [role=alert]')?.textContent).toContain(en.noSavedPrices))
})

it('opens a gross-only crop without a district, dates and labels channels, and never ranks them', async () => {
  await enter()
  await click(en.reportedPrices)
  await step(en.reportedPrices)
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
  await click('Madhya Pradesh')
  await until(() => expect(button('Tur')).toBeTruthy())
  await click('Tur')
  await until(() => expect(host.textContent).toContain(en.grossUnknown))
  expect(host.textContent).toContain('5 Dec')
  expect(host.textContent).toContain(en.retailMarket)
  expect(host.textContent).toContain(en.unverifiedMarket)
  expect(host.querySelector('.ranking, .baseline, .hero')).toBeNull()
  expect(loadSettings().districtId).toBeNull()
  expect(requests().some((url) => url.includes('/districts/') || url.includes('/quotes/'))).toBe(false)
})

it.each([
  ['en', 'light', 'First-run example'],
  ['hi', 'dark', 'पहली बार का उदाहरण'],
] as const)('labels seed prices in comparison and saved gross prices in %s (%s)', async (language, theme, label) => {
  const comparison = fixture<V2Quotes>(quotePath)
  put(quotePath, { ...comparison, history: [], rows: comparison.rows.map((row) =>
    [...row.slice(0, 7), [...row[7], 'seed_example_only']]) })
  const grossPath = base + 'gross/mp/tur/001.json'
  const gross = fixture<V2GrossPart>(grossPath)
  put(grossPath, { ...gross, rows: gross.rows.map((row, index) =>
    index === 0 ? [...row.slice(0, 7), [...row[7], 'seed_example_only']] : row) })
  saveSettings({ ...loadSettings(), ...selection, language, theme, lot: yellowLot })
  await open()
  await until(() => expect(host.querySelector('.today .hero')?.textContent).toContain(label))
  expect(document.documentElement.dataset.theme).toBe(theme)
  await navigate('#/reported/mp/tur')
  await until(() => expect(host.querySelector('.national-gross article')?.textContent).toContain(label))
  expect(host.querySelectorAll('.national-gross article')[1]?.textContent).not.toContain(label)
  await act(async () => root.unmount())
  root = createRoot(host)
  online = false
  fetchFile.mockClear()
  await open()
  await until(() => expect(host.querySelector('.national-gross article')?.textContent).toContain(label))
  expect(requests()).toEqual([])
})

it('shows a plain manual fallback when the location files cannot load offline', async () => {
  await enter()
  online = false
  await act(async () => window.dispatchEvent(new Event('offline')))
  await locate(75.78, 23.18, 100)
  await until(() => expect(host.textContent).toContain(en.locationUnavailable))
  await step(en.chooseState)
})

it('updates the quote age on resume across midnight IST', async () => {
  vi.setSystemTime(new Date('2026-12-06T18:29:59Z'))
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.national-dates')?.getAttribute('data-stale')).toBe('false'))
  vi.setSystemTime(new Date('2026-12-06T18:30:00Z'))
  await act(async () => document.dispatchEvent(new Event('visibilitychange')))
  expect(host.querySelector('.national-dates')?.getAttribute('data-stale')).toBe('true')
})

it('keeps the comparison selection intact and reopens saved gross prices offline', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  history.replaceState(null, '', '/#/reported/mp/tur')
  await open()
  await until(() => expect(host.textContent).toContain(en.retailMarket))
  expect(loadSettings()).toMatchObject(selection)
  await act(async () => root.unmount())
  root = createRoot(host)
  fetchFile.mockClear()
  online = false
  await open()
  await until(() => expect(host.textContent).toContain(en.retailMarket))
  expect(host.textContent).toContain('Cached as of')
  expect(requests()).toHaveLength(0)
  expect(loadSettings()).toMatchObject(selection)
})

const stableHealth = 'data/v2/health.json'
const quotePath = base + 'quotes/mp/soybean.json'

async function navigate(hash: string) {
  await act(async () => {
    window.location.hash = hash
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
}

function promote(replacements: Readonly<Record<string, unknown>>, retiredPath?: string) {
  const nextBase = base.replace('a'.repeat(64), 'b'.repeat(64))
  for (const path of ['catalogue.json', ...Object.keys(replacements)]) {
    const value = replacements[path] ?? fixture(base + path)
    files.set(nextBase + path, JSON.stringify(value).replaceAll('a'.repeat(64), 'b'.repeat(64)))
  }
  files.set('data/v2/latest.json', JSON.stringify(fixture('data/v2/latest.json')).replaceAll('a'.repeat(64), 'b'.repeat(64)))
  if (!retiredPath) return
  files.delete(base + retiredPath)
  // Intercept only the retired response; every other read stays in the fixture transport.
  const transport = fetchFile.getMockImplementation()!
  fetchFile.mockImplementation((url, options) => String(url).endsWith(base + retiredPath)
    ? Promise.resolve(new Response(null, { status: 404 })) : transport(url, options))
}

it.each(['ok', 'failed', 'pending', 'missing', 'mismatch'] as const)(
  'keeps the estimate and previews a verified alert only after a confirmed successful check (%s)', async (status) => {
    const path = base + 'districts/mp-dewas.json'
    const district = fixture<V2District>(path)
    put(path, { ...district,
      markets: district.markets.map((market) => ({ ...market, feePct: 0, feeSource: 'Fixture fee review', feeAsOf: '2026-12-05' })),
      routes: district.routes.map((route) => ({ ...route, method: 'road', destinationMethod: 'field_verified' })),
      validatedRoutes: [{ districtId: 'mp-dewas', marketId: 'mp-indore-main', baselineId: 'mp-dewas-main',
        cropId: 'soybean', variety: 'Yellow', grade: 'FAQ', validatedOn: '2026-12-05', validThrough: '2026-12-07',
        latestArrivalIST: '20:00' }],
    })
    const health = fixture<V2Health>(stableHealth)
    if (status === 'missing') files.set(stableHealth, null)
    else if (status === 'mismatch') put(stableHealth, { ...health, lastComplete: null })
    else put(stableHealth, { ...health, dueSlot: { ...health.dueSlot, status } })
    vi.setSystemTime(new Date('2026-12-06T10:00:00Z'))
    const districtId = 'mp-dewas'
    saveSettings({ ...loadSettings(), ...selection, districtId,
      lot: { cropId: 'soybean', districtId, variety: 'Yellow', grade: 'FAQ', confirmed: true },
      trip: { ...loadSettings().trip, vehicleId: 'pickup', rates: { pickup: 1 },
        minimumGainPerTrip: 100, loadQuintals: 20 },
    })
    await open()
    await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
    await navigate('#/alerts')
    await step(en.alertTitle)
    expect(Boolean(host.querySelector('.alert-preview time'))).toBe(status === 'ok')
  },
)

it('rechecks stable health on open and separates latest status from release coverage', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  const health = fixture<V2Health>(stableHealth)
  put(stableHealth, { ...health, dueSlot: { ...health.dueSlot, status: 'failed' }, incidents: ['fixture_failure'] })
  await navigate('#/health')
  await step(en.health)
  await until(() => expect(host.querySelector('.health')?.textContent).toContain(en.attemptFailed))
  expect(host.querySelector('.health .national-dates')?.textContent).toContain('6 Dec')
  expect(host.querySelector('.health .national-dates')?.textContent).not.toContain(en.attemptFailed)
  expect(requests().filter((url) => url.endsWith('/data/v2/health.json'))).toHaveLength(2)
})

it('defaults to the exact lot with the most quotes eligible after costs', async () => {
  const districtPath = base + 'districts/mp-ujjain.json'
  const district = fixture<V2District>(districtPath)
  put(districtPath, { ...district, availability: district.availability.map((crop) => crop.cropId === 'soybean' ?
    { ...crop, fresh: crop.fresh + 1 } : crop), markets: district.markets.map((market) =>
    market.id === 'mp-ujjain-nearest' ? { ...market, feePct: 0, feeSource: 'Fixture reviewed fee', feeAsOf: '2026-12-05' } : market) })
  const quotes = fixture<V2Quotes>(quotePath)
  put(quotePath, { ...quotes, rows: [...quotes.rows.map((row) => row[1] === 'Other' ? [row[0], 'Zebra', ...row.slice(2)] : row),
    ['mp-ujjain-nearest', 'Zebra', 'FAQ', 3900, 4100, 4200, 0, []]] })
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  expect(host.querySelector('.rank-list')?.textContent).toContain('Ujjain market')
  expect(host.textContent).not.toContain(en.missingBaselineQuote)
})

it('uses the successor state crops after a retired district advances the release', async () => {
  await enter()
  await click('Madhya Pradesh')
  await step(en.chooseDistrict)
  const state = fixture<V2State>(base + 'states/mp.json')
  const district = fixture<V2District>(base + 'districts/mp-ujjain.json')
  promote({
    'states/mp.json': { ...state, crops: state.crops.map((crop) => crop.id === 'wheat' ?
      { ...crop, id: 'buckwheat', names: { en: 'Buckwheat', hi: 'कुट्टू' }, sourceLabel: 'Buckwheat' } : crop) },
    'districts/mp-ujjain.json': { ...district, markets: district.markets.map((market) => ({
      ...market, cropIds: market.cropIds.map((id) => id === 'wheat' ? 'buckwheat' : id),
    })), availability: district.availability.map((crop) =>
      crop.cropId === 'wheat' ? { ...crop, cropId: 'buckwheat' } : crop) },
  }, 'districts/mp-ujjain.json')
  await click('Ujjain')
  await step(en.chooseCrop)
  expect(host.querySelector('.national-options')?.textContent).toContain('Buckwheat')
  await click('Buckwheat')
  await until(() => expect(loadSettings().cropId).toBe('buckwheat'))
})

it('retries retired gross prices on the latest release once', async () => {
  await enter()
  const path = 'gross/mp/index.json'
  promote({ [path]: fixture(base + path) }, path)
  await click(en.reportedPrices)
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
  await click('Madhya Pradesh')
  await until(() => expect(button('Tur')).toBeTruthy())
  expect(requests().filter((url) => url.endsWith('/latest.json'))).toHaveLength(2)
})

it('reopens a saved gross crop offline through the comparison UI', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  history.replaceState(null, '', '/#/reported/mp/tur')
  await open()
  await until(() => expect(host.textContent).toContain(en.retailMarket))
  await navigate('#/')
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await act(async () => root.unmount())
  root = createRoot(host)
  online = false
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await click([...host.querySelectorAll<HTMLButtonElement>('.today button')].find((item) => item.getAttribute('aria-label')?.includes('Ujjain,'))!.textContent!.trim())
  await click(en.reportedPrices)
  await until(() => expect(button('Madhya Pradesh')).toBeTruthy())
  await click('Madhya Pradesh')
  await until(() => expect(button('Tur')).toBeTruthy())
  await click('Tur')
  await until(() => expect(host.textContent).toContain(en.retailMarket))
  expect(loadSettings()).toMatchObject(selection)
})

it('restores the saved pilot district when a rollback left a stale national state ID', async () => {
  saveSettings({ ...loadSettings(), ...selection, stateId: 'ld' })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  expect(host.textContent).toContain('Ujjain')
})

it('restores the saved state draft before choosing a nearby district', async () => {
  saveSettings({ ...loadSettings(), ...selection, cropId: 'wheat' })
  await open()
  await until(() => expect(button('Dewas')).toBeTruthy())
  const area = [...host.querySelectorAll<HTMLButtonElement>('.today button')].find((item) => item.getAttribute('aria-label')?.includes('Ujjain,'))!
  await act(async () => area.click())
  await until(() => expect(button('Lakshadweep')).toBeTruthy())
  await click('Lakshadweep')
  await step('Lakshadweep')
  await click(en.backToSaved)
  await click('Dewas')
  await until(() => expect(loadSettings()).toMatchObject({ stateId: 'mp', districtId: 'mp-dewas', cropId: 'wheat' }))
})

it('loads only plausible GPS state shards and tolerates an unavailable candidate', async () => {
  const path = base + 'catalogue.json'
  const catalogue = fixture<V2Catalogue>(path)
  const template = catalogue.states[0]!
  put(path, { ...catalogue, states: [...catalogue.states, ...['rj', 'kl'].map((id) => ({ ...template, id,
    lgdCode: id === 'rj' ? '8' : '32', hasPolygons: true, hasComparison: false, hasGross: false, sourceLabels: [],
  }))] })
  const anchorPath = base + 'geography/anchors.json'
  const anchors = fixture<V2Anchors>(anchorPath)
  put(anchorPath, { ...anchors, districts: [...anchors.districts,
    { stateId: 'rj', districtId: 'rj-nearby', names: { en: 'Nearby', hi: 'पास' }, anchor: [75.8, 24] },
    { stateId: 'kl', districtId: 'kl-distant', names: { en: 'Distant', hi: 'दूर' }, anchor: [76.2, 10] },
  ] })
  await enter()
  await locate(75.78, 23.18, 100)
  await step(en.locationConfirm)
  expect(button('Ujjain')).toBeTruthy()
  expect(requests().some((url) => /\/(states|polygons)\/kl.json$/.test(url))).toBe(false)
})

it('allows another GPS request after visiting Data Health cancels the first', async () => {
  await enter()
  await click(en.location)
  await navigate('#/health')
  await step(en.health)
  await navigate('#/')
  await step(en.chooseState)
  expect(button(en.location).disabled).toBe(false)
  await locate(75.78, 23.18, 100)
  await step(en.locationConfirm)
})

it('shows the capture but omits unverified feed check time', async () => {
  files.set(stableHealth, null)
  await enter()
  expect(host.querySelector('.national-dates')?.textContent).toContain('Reports so far · 6 Dec')
  expect(host.querySelector('.national-dates')?.textContent).not.toContain('checked')
  expect(host.querySelector('.national-dates time')?.getAttribute('datetime')).toBe('2026-12-06T09:46:00Z')
})

it('shows the minimum and maximum alongside the modal in national mandi detail', async () => {
  history.replaceState(null, '', '/#/mandi/mp-dewas-main')
  saveSettings({ ...loadSettings(), ...selection, lot: yellowLot })
  await open()
  await until(() => expect(host.querySelector('dialog h1')?.textContent).toContain('Dewas'))
  for (const price of [4130.25, 4200.50, 4288.75]) {
    expect(host.querySelector('dialog')?.textContent).toContain(formatters('en').rupees(price))
  }
})

it('shows the national release after cold Data Health to About on a bridge', async () => {
  history.replaceState(null, '', '/#/health')
  await open()
  await step(en.health)
  await until(() => expect(host.querySelector('.national-dates')).toBeTruthy())
  await act(async () => host.querySelector<HTMLElement>('main a[href="#/about"]')!.click())
  await step(en.about)
  await until(() => expect(host.querySelector('.about')?.textContent).toContain('a'.repeat(64)))
  expect(requests().some((url) => url.includes('/data/v1/'))).toBe(false)
})

it('uses the same 24-hour IST time in the feed check and capture on Today', async () => {
  await enter()
  const dates = host.querySelector('.national-dates')?.textContent
  expect(dates).toContain('15:15 IST')
  expect(dates).toContain('15:16 IST')
})

it('puts spaces around the quote-date separators in the comparison text', async () => {
  saveSettings({ ...loadSettings(), ...selection, lot: yellowLot })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  expect(host.querySelector('.hero-source-link')?.textContent).toContain(' · 6 Dec')
})

it.each([
  ['en', 'FAQ?'],
  ['hi', 'FAQ है?'],
] as const)('keeps the last lot word and question mark together in %s', async (language, ending) => {
  saveSettings({ ...loadSettings(), ...selection, language, lot: { ...yellowLot, confirmed: false } })
  await open()
  await until(() => expect(host.querySelector('.today .hero-lot')).toBeTruthy())
  const prompt = host.querySelector('.hero-lot summary')
  expect(prompt?.querySelector('.sep [aria-hidden="true"]')?.textContent).toBe('·')
  const lastWord = prompt?.querySelector('.lot-question')
  expect(lastWord?.textContent).toBe(ending)
  expect(prompt?.textContent?.endsWith(ending)).toBe(true)
  const css = readFileSync(new FileURL('./vivid.css', import.meta.url), 'utf8')
  expect(css).toMatch(/\.lot-question\s*\{[^}]*white-space:\s*nowrap/)
})

it('practices voice with the current crop and opens manual crop selection without the microphone', async () => {
  const start = vi.fn()
  vi.stubGlobal('SpeechRecognition', class { start = start })
  saveSettings({ ...loadSettings(), ...selection })
  try {
    await open()
    await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
    await import('./components/VoicePractice')
    await click(en.speak)
    await until(() => expect(host.querySelector('dialog[open]')?.textContent).toContain('The microphone is off.'))
    await click('Start practice')
    expect(host.querySelector('dialog [role=status]')?.textContent).toContain('listening')
    await click('Show sample phrase')
    expect(host.querySelector('dialog q')?.textContent).toContain('Soybean')
    await click('See comparison')
    expect(document.activeElement?.classList.contains('voice-invite')).toBe(true)
    await click(en.speak)
    await click(en.chooseCrop)
    await step(en.chooseCrop)
    expect(button('Soybean')).toBeTruthy()
    expect(start).not.toHaveBeenCalled()
  } finally {
    vi.stubGlobal('SpeechRecognition', undefined)
  }
})

it('uses a native compact disclosure for the itemised national calculation', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.national-receipt summary')).toBeTruthy())
  const disclosure = host.querySelector<HTMLDetailsElement>('.national-receipt')!
  expect(disclosure.classList.contains('state-panel')).toBe(false)
  expect(disclosure.open).toBe(false)
  await act(async () => disclosure.querySelector('summary')!.click())
  expect(disclosure.open).toBe(true)
  expect(disclosure.querySelector('dl')?.textContent).toContain(en.feeOnGross)
})

it('pins each national picker row to the start with a 48 px target', () => {
  const css = readFileSync(new FileURL('./components/National.css', import.meta.url), 'utf8')
  const row = css.match(/\.national-options \.button\s*\{([^}]+)\}/)?.[1]
  expect(row).toMatch(/justify-content:\s*start/)
  expect(row).toMatch(/text-align:\s*start/)
  expect(row).toMatch(/padding-inline:\s*12px/)
  expect(css).toMatch(/\.national \.button[^{}]*\{[^}]*min-block-size:\s*48px/)
})

it('shows a cached v2 release on a cold offline About visit after migrating pilot settings', async () => {
  saveSettings({ ...loadSettings(), districtId: selection.districtId, cropId: selection.cropId })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await until(() => expect([...cache.keys()].some((key) => key.includes('/selection/mp/mp-ujjain/soybean'))).toBe(true))
  await act(async () => root.unmount())
  root = createRoot(host)
  online = false
  history.replaceState(null, '', '/#/about')
  fetchFile.mockClear()
  await open()
  await step(en.about)
  await until(() => expect(host.querySelector('.about code')?.textContent).toBe('a'.repeat(64)))
  await until(() => expect(requests()).toEqual([import.meta.env.BASE_URL + 'regions/manifest.json']))
})

async function setOnline(value: boolean) {
  online = value
  await act(async () => window.dispatchEvent(new Event(value ? 'online' : 'offline')))
}

async function saveBothCrops() {
  giveWheatQuotes()
  saveSettings({ ...loadSettings(), ...selection, cropId: 'wheat' })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await click('Wheat')
  await step(en.chooseCrop)
  await click('Soybean')
  await until(() => expect(loadSettings()).toMatchObject(selection))
}

async function openWheatWithoutQuotes() {
  saveSettings({ ...loadSettings(), ...selection, cropId: 'wheat' })
  await open()
  await until(() => expect(button('Dewas')).toBeTruthy())
}

it('issue 1 waits for reconnect before listing districts', async () => {
  const latest = await refreshRace({ reconnect: true })
  fetchFile.mockClear()
  await click('Ujjain, ' + en.changeArea)
  await step(en.chooseState)
  await click('Madhya Pradesh')
  await latest.finish()
  await step(en.chooseDistrict)
  showCapture(successorCapture)
  expect(button('Ujjain district')).toBeTruthy()
  expect(requests().some((url) => url.endsWith(latestPath))).toBe(false)
})

it('issue 2 refreshes Tur opened during reconnect', async () => {
  const latest = await refreshRace({ reconnect: true })
  for (const path of ['gross/mp/index.json', 'gross/mp/tur/001.json']) {
    put(successorBase + path, { ...fixture<object>(base + path), releaseId: 'b'.repeat(64) })
  }
  await navigate('#/reported/mp')
  await until(() => expect(button('Tur')).toBeTruthy())
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(predecessorCapture)
  const tur = delayNext(successorBase + 'gross/mp/tur/001.json')
  await latest.finish()
  await tur.started()
  showCapture(predecessorCapture)
  expect(host.textContent).toContain('Cached as of')
  await tur.finish()
  await until(() => showCapture(successorCapture))
  expect(host.querySelector('.national-gross article')).toBeTruthy()
  expect(host.textContent).not.toContain('Cached as of')
})

async function openSavedTurReleases(promoteRelease: () => void) {
  giveTurTwoPages()
  history.replaceState(null, '', '/#/reported/mp/tur')
  await open()
  await until(() => expect(host.querySelector('select')?.value).toBe('001'))
  await act(async () => root.unmount())
  root = createRoot(host)
  vi.setSystemTime(new Date('2026-12-07T00:01:00Z'))
  promoteRelease()
  for (const path of ['gross/mp/index.json', 'gross/mp/tur/002.json']) {
    files.set(successorBase + path, files.get(base + path)!.replaceAll('a'.repeat(64), 'b'.repeat(64)))
  }
  history.replaceState(null, '', '/#/reported/mp/tur/002')
  await open()
  await until(() => expect(host.querySelector('select')?.value).toBe('002'))
  await setOnline(false)
  fetchFile.mockClear()
  await click(en.back)
  await until(() => expect(button('Tur')).toBeTruthy())
}

it('issue 3 opens the newest saved Tur release first and keeps pages separate', async () => {
  await openSavedTurReleases(publishSuccessor)
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(successorCapture)
  expect(host.querySelector('select')?.value).toBe('002')
  await click(en.back)
  await until(() => expect(host.querySelectorAll('.national-options button')).toHaveLength(2))
  await act(async () => {
    host.querySelectorAll<HTMLButtonElement>('.national-options button')[1]!.click()
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })
  await until(() => expect(host.querySelector('select')?.value).toBe('001'))
  showCapture(predecessorCapture)
  expect(requests()).toEqual([])
})

it('issue 4 remembers offline Wheat after online verification', async () => {
  await saveBothCrops()
  await setOnline(false)
  await click('Soybean')
  await step(en.chooseCrop)
  await click('Wheat')
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat'))
  expect(loadSettings()).toMatchObject(selection)
  const latest = delayNext(latestPath)
  await setOnline(true)
  await latest.started()
  expect(loadSettings()).toMatchObject(selection)
  await latest.finish()
  await until(() => expect(host.textContent).not.toContain(en.savedQuotes))
  expect(loadSettings()).toMatchObject({ ...selection, cropId: 'wheat' })
  await act(async () => root.unmount())
  root = createRoot(host)
  await open()
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat'))
})

it('issue 5 explains unsaved Dewas without leaving Ujjain', async () => {
  await openWheatWithoutQuotes()
  await setOnline(false)
  await click('Dewas')
  await until(() => expect(host.querySelector('.refresh-notice')?.textContent).toContain('Dewas'))
  expect(host.querySelector('.refresh-notice')?.textContent).toContain('offline')
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Ujjain')
  expect(host.querySelector('.today .state-panel')?.textContent).toContain(en.noQuotes)
  expect(loadSettings().districtId).toBe('mp-ujjain')
})

it('issue 6 rechecks the release on Retry when Soybean disappears', async () => {
  await pick()
  files.set(quotePath, null)
  await click('Soybean')
  await until(() => expect(button(en.retry)).toBeTruthy())
  publishSuccessor(true)
  files.delete(quotePath)
  fetchFile.mockClear()
  await click(en.retry)
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
  await step(en.chooseCrop)
  showCapture(successorCapture)
  expect(host.querySelector('.national-options')?.textContent).not.toContain('Soybean')
  expect(loadSettings().cropId).not.toBe('soybean')
  expect(requests()).not.toContainEqual(expect.stringContaining(quotePath))
})

it('issue 7 opens saved Wheat after the Dewas release check fails', async () => {
  await saveBothCrops()
  await click('Soybean')
  await step(en.chooseCrop)
  await click(en.back)
  await step(en.chooseDistrict)
  promote({}, 'districts/mp-dewas.json')
  files.set(latestPath, null)
  await click('Dewas')
  await until(() => expect(button(en.retry)).toBeTruthy())
  await click(en.backToSaved)
  await setOnline(false)
  await click('Soybean')
  await step(en.chooseCrop)
  await click('Wheat')
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat'))
  expect(host.textContent).toContain(en.savedQuotes)
  expect(host.querySelector('.today .hero')).toBeTruthy()
})

it('issue 8 cancels pending Dewas when Change area opens', async () => {
  await openWheatWithoutQuotes()
  const latest = delayNext(latestPath)
  await click('Dewas')
  await latest.started()
  await click('Ujjain, ' + en.changeArea)
  expect(host.querySelector('main h1')?.textContent).toBe(en.chooseState)
  await latest.finish()
  await step(en.chooseState)
  expect(loadSettings()).toMatchObject({ ...selection, cropId: 'wheat' })
  expect([...cache.keys()].some((key) => key.includes('/selection/mp/mp-dewas/'))).toBe(false)
  await click(en.backToSaved)
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Ujjain'))
})

it('issue 9 shows an empty offline directory with only a comparison saved', async () => {
  saveSettings({ ...loadSettings(), ...selection })
  await open()
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await setOnline(false)
  await click('Ujjain, ' + en.changeArea)
  await step(en.chooseState)
  fetchFile.mockClear()
  await click(en.reportedPrices)
  await until(() => expect(host.querySelector('.national-gross')?.textContent).toContain(en.noSavedPrices))
  expect(host.querySelector('.national-options')).toBeNull()
  expect(requests()).toEqual([])
})

it('review 1 keeps the reconnect refresh running after Back to saved', async () => {
  const latest = await refreshRace({ reconnect: true })
  await click('Soybean')
  await step(en.chooseCrop)
  await click(en.backToSaved)
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  showCapture(predecessorCapture)
  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Ujjain district')
  expect(host.textContent).not.toContain('Cached as of')
})

it('review 2 retries Soybean with the verified state when that shard goes offline', async () => {
  await pick()
  files.set(quotePath, null)
  await click('Soybean')
  await until(() => expect(button(en.retry)).toBeTruthy())
  files.delete(quotePath)
  files.set(base + 'states/mp.json', null)
  fetchFile.mockClear()
  await click(en.retry)
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  expect(requests().filter((url) => url.endsWith(latestPath))).toHaveLength(1)
  expect(requests()).toContainEqual(expect.stringContaining(quotePath))
  expect(requests()).not.toContainEqual(expect.stringContaining('states/mp.json'))
  expect(requests()).not.toContainEqual(expect.stringContaining('districts/mp-ujjain.json'))
  expect(loadSettings()).toMatchObject(selection)
})

it('review 3 skips the Dewas cache write if Change area opens during a Web Lock wait', async () => {
  await openWheatWithoutQuotes()
  const key = '/selection/mp/mp-dewas/wheat'
  const original = Object.getOwnPropertyDescriptor(navigator, 'locks')
  let release!: () => void
  const lock = new Promise<void>((resolve) => { release = resolve })
  let waiting = false
  const locks = {
    async request(path: string, write: () => Promise<boolean>) {
      if (path.endsWith(key)) {
        waiting = true
        await lock
      }
      return write()
    },
  }
  Object.defineProperty(navigator, 'locks', { configurable: true, value: locks })
  try {
    await click('Dewas')
    await until(() => expect(waiting).toBe(true))
    await click('Ujjain, ' + en.changeArea)
    await step(en.chooseState)
  } finally {
    await act(async () => release())
    if (original) Object.defineProperty(navigator, 'locks', original)
    else Reflect.deleteProperty(navigator, 'locks')
  }
  expect([...cache.keys()].some((path) => path.endsWith(key))).toBe(false)
  expect(loadSettings()).toMatchObject({ ...selection, cropId: 'wheat' })
  expect(host.querySelector('main h1')?.textContent).toBe(en.chooseState)
})

it('second review 1 reuses the successor state downloaded during reconnect', async () => {
  const latest = await refreshRace({ reconnect: true })
  const quote = delayNext(successorBase + 'quotes/mp/soybean.json')
  await click('Ujjain, ' + en.changeArea)
  await step(en.chooseState)
  await click('Madhya Pradesh')
  await latest.finish()
  await quote.started()
  const statePath = successorBase + 'states/mp.json'
  files.set(statePath, null)
  await quote.finish()
  await step(en.chooseDistrict)
  showCapture(successorCapture)
  expect(button('Ujjain district')).toBeTruthy()
  expect(requests().filter((url) => url.endsWith(statePath))).toHaveLength(1)
})

it('second review 2 shows the new no-reports notice when saved Tur loses gross coverage', async () => {
  history.replaceState(null, '', '#/reported/mp/tur')
  await open()
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  await setOnline(false)
  await click(en.back)
  await until(() => expect(button('Tur')).toBeTruthy())
  await click('Tur')
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(predecessorCapture)
  expect(host.textContent).toContain('Cached as of')

  publishSuccessor()
  const path = successorBase + 'catalogue.json'
  const catalogue = JSON.parse(files.get(path)!) as V2Catalogue
  put(path, { ...catalogue, states: catalogue.states.map((state) => state.id === 'mp'
    ? { ...state, hasGross: false } : state) })
  await setOnline(true)
  await until(() => expect(host.textContent).toContain(en.noStateReports))
  showCapture(successorCapture)
  expect(host.querySelector('.national-gross article')).toBeNull()
  expect(host.textContent).not.toContain(en.updateFailed)
  expect(host.textContent).not.toContain(en.retry)
  expect(host.textContent).not.toContain('Cached as of')
})

it('second review 3 distinguishes saved Tur pages with matching capture labels in both languages', async () => {
  await openSavedTurReleases(() => promote({}))
  const checkButtons = (page: string) => {
    const buttons = [...host.querySelectorAll<HTMLButtonElement>('.national-options button')]
    expect(buttons).toHaveLength(2)
    for (const [i, button] of buttons.entries()) {
      const label = page + ' ' + (2 - i)
      expect(button.textContent).toContain(label)
      expect(button.getAttribute('aria-label') ?? button.textContent).toContain(label)
      expect(button.querySelector('small')?.closest('[aria-hidden=true]')).toBeNull()
    }
  }
  checkButtons('Page')
  await click(en.languageGlyph)
  await click('हिन्दीHindi')
  await until(() => checkButtons('पन्ना'))
  expect(requests()).toEqual([])
})

async function chooseMpDuringRefresh() {
  await click('Ujjain, ' + en.changeArea)
  await step(en.chooseState)
  await click('Madhya Pradesh')
}

it('third review 1 applies the reconnect result after cancelling the state selection', async () => {
  const latest = await refreshRace({ reconnect: true })
  await chooseMpDuringRefresh()
  await click(en.backToSaved)
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  showCapture(predecessorCapture)
  await latest.finish()
  await until(() => showCapture(successorCapture))
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Ujjain district')
  expect(host.textContent).not.toContain('Cached as of')

  // A later failed check must label the retained capture even after the same cancellation.
  await setOnline(false)
  files.set(latestPath, null)
  const failed = delayNext(latestPath)
  await setOnline(true)
  await failed.started()
  await click('Ujjain district, ' + en.changeArea)
  await step(en.chooseState)
  await click('Madhya Pradesh (MP)')
  await click(en.backToSaved)
  await failed.finish()
  await until(() => expect(host.textContent).toContain(en.savedQuotes))
  showCapture(successorCapture)
  expect(host.textContent).toContain('Cached as of')
})

function publishSingleTurPage() {
  publishSuccessor()
  for (const path of ['gross/mp/index.json', 'gross/mp/tur/001.json']) {
    put(successorBase + path, { ...fixture<object>(base + path), releaseId: 'b'.repeat(64) })
  }
}

it('third review 2 opens the remaining Tur page when the successor drops page 002', async () => {
  giveTurTwoPages()
  history.replaceState(null, '', '#/reported/mp/tur/002')
  await open()
  await until(() => expect(host.querySelector('select')?.value).toBe('002'))
  await setOnline(false)
  publishSingleTurPage()
  fetchFile.mockClear()
  await setOnline(true)
  await until(() => showCapture(successorCapture))
  expect(host.querySelectorAll('.national-gross article')).toHaveLength(3)
  expect(host.textContent).not.toContain(en.noQuotes)
  expect(host.textContent).not.toContain('Cached as of')
  expect(requests()).toContainEqual(expect.stringContaining(successorBase + 'gross/mp/tur/001.json'))
  expect(requests()).not.toContainEqual(expect.stringContaining(successorBase + 'gross/mp/tur/002.json'))
  await until(() => expect(window.location.hash).toBe('#/reported/mp/tur'))
  await setOnline(false)
  await act(async () => root.unmount())
  root = createRoot(host)
  await open()
  await until(() => expect(host.querySelectorAll('.national-gross article')).toHaveLength(3))
  showCapture(successorCapture)
})

it('third review 3 reuses the verified Ujjain district at the next picker step', async () => {
  const latest = await refreshRace({ reconnect: true })
  const quote = delayNext(successorBase + 'quotes/mp/soybean.json')
  await chooseMpDuringRefresh()
  await latest.finish()
  await quote.started()
  const districtPath = successorBase + 'districts/mp-ujjain.json'
  files.set(districtPath, null)
  await quote.finish()
  await step(en.chooseDistrict)
  await click('Ujjain district')
  await step(en.chooseCrop)
  expect(button('Buckwheat')).toBeTruthy()
  expect(requests().filter((url) => url.endsWith(districtPath))).toHaveLength(1)
})

it('third review 4 persists verified offline Wheat while the state picker is open', async () => {
  await saveBothCrops()
  await setOnline(false)
  await click('Soybean')
  await step(en.chooseCrop)
  await click('Wheat')
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat'))
  const latest = delayNext(latestPath)
  await setOnline(true)
  await latest.started()
  await chooseMpDuringRefresh()
  expect(loadSettings()).toMatchObject(selection)
  await latest.finish()
  await step(en.chooseDistrict)
  await click(en.backToSaved)
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat'))
  expect(loadSettings()).toMatchObject({ ...selection, cropId: 'wheat' })
  expect(host.textContent).not.toContain(en.retry)
  expect(host.textContent).not.toContain('Cached as of')

  // A confirmed replacement wins even if a later Wheat check is still downloading.
  await setOnline(false)
  promote({
    'states/mp.json': JSON.parse(files.get(base + 'states/mp.json')!),
    'districts/mp-ujjain.json': JSON.parse(files.get(base + 'districts/mp-ujjain.json')!),
    'quotes/mp/wheat.json': JSON.parse(files.get(base + 'quotes/mp/wheat.json')!),
    'quotes/mp/soybean.json': fixture(quotePath),
  })
  const wheat = delayNext(successorBase + 'quotes/mp/wheat.json')
  await setOnline(true)
  await wheat.started()
  await click('Wheat')
  await step(en.chooseCrop)
  await click('Soybean')
  await until(() => expect(loadSettings()).toMatchObject(selection))
  await wheat.finish()
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Soybean')
  expect(loadSettings()).toMatchObject(selection)
})

it('third review 5 uses the newest saved state name and aliases in the offline directory', async () => {
  giveTurTwoPages()
  history.replaceState(null, '', '#/reported/mp/tur/002')
  await open()
  await until(() => expect(host.querySelector('select')?.value).toBe('002'))
  await act(async () => root.unmount())
  root = createRoot(host)
  vi.setSystemTime(new Date('2026-12-07T00:01:00Z'))
  publishSingleTurPage()
  const path = successorBase + 'catalogue.json'
  const catalogue = JSON.parse(files.get(path)!) as V2Catalogue
  put(path, { ...catalogue, states: catalogue.states.map((state) => state.id === 'mp'
    ? { ...state, sourceLabels: [...state.sourceLabels, 'New MP alias'] } : state) })
  history.replaceState(null, '', '#/reported/mp/tur')
  await open()
  await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
  showCapture(successorCapture)
  await setOnline(false)
  await navigate('#/reported')
  await until(() => expect(host.querySelectorAll('.national-options button')).toHaveLength(1))
  expect(button('Madhya Pradesh (MP)')).toBeTruthy()
  await search('New MP alias')
  expect(button('Madhya Pradesh (MP)')).toBeTruthy()
})

// Keep the clock fixed so a second verification cannot win by wall time alone.
async function duringSoybeanCommit(browse: () => Promise<void>) {
  await pick()
  await click('Soybean')
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  await setOnline(false)
  const original = Object.getOwnPropertyDescriptor(navigator, 'locks')
  let release!: () => void
  const lock = new Promise<void>((resolve) => { release = resolve })
  let waiting = false
  Object.defineProperty(navigator, 'locks', { configurable: true, value: {
    async request(path: string, write: () => Promise<boolean>) {
      if (path.endsWith('/selection/mp/mp-ujjain/soybean')) {
        waiting = true
        await lock
      }
      return write()
    },
  } })
  try {
    await setOnline(true)
    await until(() => expect(waiting).toBe(true))
    await browse()
  } finally {
    await act(async () => release())
    if (original) Object.defineProperty(navigator, 'locks', original)
    else Reflect.deleteProperty(navigator, 'locks')
  }
}

it('final review 1 keeps parked Soybean saved after Wheat confirms a newer release', async () => {
  await duringSoybeanCommit(async () => {
    publishSuccessor()
    await click('Soybean')
    await step(en.chooseCrop)
    await click('Wheat')
    await until(() => expect(button('Buckwheat')).toBeTruthy())
    showCapture(successorCapture)
  })
  showCapture(successorCapture)
  await click(en.backToSaved)
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  showCapture(predecessorCapture)
  expect(host.textContent).toContain(en.savedQuotes)
  expect(host.textContent).toContain('Cached as of')
})

it('final review 2 keeps live Tur on its newer verification when the parent commit finishes', async () => {
  await duringSoybeanCommit(async () => {
    publishSingleTurPage()
    await navigate('#/reported/mp')
    await until(() => expect(button('Tur')).toBeTruthy())
    await setOnline(false)
    await setOnline(true)
    await until(() => showCapture(successorCapture))
    await click('Tur')
    await until(() => expect(host.querySelector('.national-gross article')).toBeTruthy())
    showCapture(successorCapture)
  })
  showCapture(successorCapture)
  expect(host.querySelector('.national-gross article')).toBeTruthy()
  expect(host.textContent).not.toContain('Cached as of')
})

it('final review 3 confirms Wheat without downloading verified picker files again after reconnect', async () => {
  giveWheatQuotes()
  await duringSoybeanCommit(chooseMpDuringRefresh)
  await step(en.chooseDistrict)
  files.set(base + 'districts/mp-ujjain.json', null)
  fetchFile.mockClear()
  await click('Ujjain')
  await step(en.chooseCrop)
  await click('Wheat')
  expect(requests().map((url) => url.split(base).at(-1))).toEqual(['quotes/mp/wheat.json'])
  await until(() => expect(loadSettings()).toMatchObject({ ...selection, cropId: 'wheat' }))
  expect(host.querySelector('.today .hero')).toBeTruthy()
  expect(host.textContent).not.toContain('Cached as of')
})

it('final review round 2 accepts duplicate delivery of the successor and keeps the later check', async () => {
  const latest = await refreshRace({ reconnect: true })
  const quotes = delayNext(successorBase + 'quotes/mp/soybean.json')
  await latest.finish()
  await quotes.started()

  // The same immutable release can come with a later health report and check time.
  const checkedAt = '2026-12-07T00:02:00Z'
  vi.setSystemTime(new Date(checkedAt))
  const health = JSON.parse(files.get(stableHealth)!) as V2Health
  put(stableHealth, { ...health, feeds: health.feeds.map((feed) => feed.source === 'daily'
    ? { ...feed, checkedAt: '2026-12-06T10:01:00Z' } : feed) })
  await click('Soybean')
  await step(en.chooseCrop)
  await click('Wheat')
  await until(() => expect(button('Buckwheat')).toBeTruthy())
  showCapture(successorCapture)
  expect(host.textContent).toContain('checked 15:31 IST')
  fetchFile.mockClear()
  await quotes.finish()
  expect(button('Buckwheat')).toBeTruthy()
  await click(en.backToSaved)
  await until(() => expect(host.querySelector('.today .hero')).toBeTruthy())
  showCapture(successorCapture)
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Soybean')
  expect(host.textContent).toContain('checked 15:31 IST')
  expect(host.textContent).not.toContain(en.savedQuotes)
  await setOnline(false)
  expect(host.textContent).toContain('Cached as of ' + formatters('en').timestamp(checkedAt))
  expect(requests()).toEqual([])
})

it('final review round 2 reopens Ujjain Wheat offline after choosing Dewas Soybean', async () => {
  await saveBothCrops()
  await click('Soybean')
  await step(en.chooseCrop)
  await click(en.back)
  await step(en.chooseDistrict)
  await click('Dewas')
  await step(en.chooseCrop)
  await click('Soybean')
  await until(() => expect(loadSettings().districtId).toBe('mp-dewas'))

  await setOnline(false)
  fetchFile.mockClear()
  await click('Soybean')
  await step(en.chooseCrop)
  await click(en.back)
  await step(en.chooseDistrict)
  await click('Ujjain')
  expect(requests()).toEqual([])
  await step(en.chooseCrop)
  await click('Wheat')
  await until(() => expect(host.querySelector('.today .context-chips')?.textContent).toContain('Wheat'))
  expect(host.querySelector('.today .context-chips')?.textContent).toContain('Ujjain')
  expect(host.querySelector('.today .hero')).toBeTruthy()
  expect(host.textContent).toContain(en.savedQuotes)
  expect(requests()).toEqual([])
})
