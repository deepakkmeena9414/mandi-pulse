// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { URL as FileURL } from 'node:url'
import { act, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import type { Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { release } from '../fixtures/nov-29'
import { App } from './App'
import { en } from './i18n/en'
import { hi } from './i18n/hi'
import { loadAboutManifest, loadBundle, loadCatalogue, loadHealth } from './lib/published'
import { compareTrips } from './lib/trip'
import { formatters } from './lib/format'
import { fill } from './i18n/fill'
import { loadSettings, saveSettings } from './lib/settings'
import type { Settings } from './lib/settings'

vi.mock('./lib/published', async (importOriginal) => ({
  ...await importOriginal<typeof import('./lib/published')>(),
  loadAboutManifest: vi.fn(),
  loadBundle: vi.fn(),
  loadCatalogue: vi.fn(),
  loadHealth: vi.fn(),
}))

let root: Root
let host: HTMLDivElement
let returnPosition: PositionCallback

function find<T extends Element>(selector: string, name?: string) {
  const match = [...host.querySelectorAll<T>(selector)].find((element) =>
    name === undefined || element.textContent?.trim() === name || element.getAttribute('aria-label') === name,
  )
  if (!match) throw new Error(`Missing ${selector} ${name ?? ''}`)
  return match
}

function click(element: HTMLElement) {
  act(() => element.click())
}

function changeInput(id: string, value: string) {
  const input = find<HTMLInputElement>(`#${id}`)
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value)
    input.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

async function openApp(settings: Partial<Settings> = {}) {
  saveSettings({ ...loadSettings(), cropId: 'radish', ...settings })
  await act(async () => root.render(<StrictMode><App /></StrictMode>))
}

async function openDistrictStep() {
  await openApp()
  click(find<HTMLButtonElement>('button', en.next))
  click(find<HTMLButtonElement>('button', en.location))
  expect(find('button', en.finding)).toBeTruthy()
}

async function completeGps(longitude: number, accuracy: number) {
  await act(async () => returnPosition({
    coords: { longitude, latitude: 31.53, accuracy, altitude: null, altitudeAccuracy: null, heading: null, speed: null },
    timestamp: Date.now(),
  } as GeolocationPosition))
}

const hoshiarpur = { districtId: 'hoshiarpur' }
const freshLot = { ...hoshiarpur, cropId: 'radish', variety: 'Raddish', grade: 'Grade A', confirmed: true }

function recogniseSpeech() {
  let result: ((event: { results: { 0: { transcript: string }; isFinal: boolean }[] }) => void) | null = null
  const start = vi.fn()
  vi.stubGlobal('SpeechRecognition', class {
    start() { result = this.onresult; start() }
    abort() {}
    onresult = null
  })
  return { start, say: (transcript: string) => act(() => result?.({ results: [{ 0: { transcript }, isFinal: true }] })) }
}

beforeEach(async () => {
  await Promise.all([import('./components/Onboarding'), import('./components/VoiceOverlay'), import('./components/Receipt'), import('./components/TripEditor')])
  vi.clearAllMocks()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { getCurrentPosition(callback: PositionCallback) { returnPosition = callback } },
  })
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true,
    value(this: HTMLDialogElement) { this.open = true },
  })
  Object.defineProperty(HTMLDialogElement.prototype, 'close', {
    configurable: true,
    value(this: HTMLDialogElement) { this.open = false },
  })
  vi.mocked(loadAboutManifest).mockResolvedValue(release.manifest)
  vi.mocked(loadBundle).mockResolvedValue({ release, saved: false })
  vi.mocked(loadHealth).mockRejectedValue(new Error('No report in this fixture'))
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-29T12:30:00Z'))
  localStorage.clear()
  history.replaceState(null, '', '/')
  host = document.createElement('div')
  document.body.append(host)
  root = createRoot(host)
})

afterEach(() => {
  act(() => root.unmount())
  host.remove()
  vi.useRealTimers()
  vi.restoreAllMocks()
  Reflect.deleteProperty(navigator, 'geolocation')
  Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal')
  Reflect.deleteProperty(HTMLDialogElement.prototype, 'close')
})

describe('review regressions', () => {
  it.each([['hi', hi, 'गुरदासपुर'], ['en', en, 'Gurdaspur']] as const)(
    'finds a district by either script in the %s picker', async (language, t, districtName) => {
      await openApp({ language })
      click(find<HTMLButtonElement>('button', t.next))
      const search = find<HTMLInputElement>('input[type="search"]')
      search.id = 'district-search'
      for (const query of ['gUrDaS', 'गुरदास']) {
        changeInput(search.id, query)
        expect([...host.querySelectorAll('.district-choice')].map((entry) => entry.textContent)).toEqual([districtName])
      }
    },
  )

  it('finds the district by a configured previous Hindi market name', async () => {
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...release, catalogue: { ...release.catalogue, districts: release.catalogue.districts.map((district) =>
        district.id === hoshiarpur.districtId ? { ...district, searchAliases: ['टांडा उड़मुड़'] } : district) },
    } })
    await openApp({ language: 'hi' })
    click(find<HTMLButtonElement>('button', hi.next))
    const search = find<HTMLInputElement>('input[type="search"]')
    search.id = 'district-search'
    changeInput(search.id, 'टांडा उड़मुड़')
    expect([...host.querySelectorAll('.district-choice')].map((entry) => entry.textContent)).toEqual(['होशियारपुर'])
  })

  it.each([
    ['en', 'Kalanaur', 'Tanda Urmur', 'This is a preview. No notifications are sent yet.'],
    ['hi', 'कलानौर', 'टांडा उरमुड़', 'यह सिर्फ़ नमूना है। अभी कोई सूचना नहीं भेजी जाती।'],
  ] as const)('shows the preview-only scope by the %s alert switch and saves the preference', async (language, market, baseline, help) => {
    history.replaceState(null, '', '#/alerts')
    await openApp({ ...hoshiarpur, language, lot: freshLot })
    await act(async () => { await import('./components/Alerts') })
    const preview = find('.alert-preview')
    expect(preview.textContent).toContain(market)
    expect(preview.textContent).toContain(baseline)
    expect(preview.querySelector('.sep')).toBeTruthy()
    expect(find('.alert-screen').textContent).not.toMatch(/Telegram|Coming soon/i)
    const preference = find<HTMLButtonElement>('button[role="switch"]')
    expect(preference.closest('.alert-switch')?.querySelector(`#${preference.getAttribute('aria-describedby')}`)?.textContent).toBe(help)
    click(preference)
    expect(preference.getAttribute('aria-checked')).toBe('false')
    expect(loadSettings().alertWhenPays).toBe(false)
  })

  it.each([
    ['en', 'A?'],
    ['hi', 'A है?'],
  ] as const)('keeps the last lot word and question mark together with the pilot separator in %s', async (language, ending) => {
    await openApp({ ...hoshiarpur, language, lot: { ...freshLot, confirmed: false } })
    const prompt = find('.hero-lot summary')
    expect(prompt.querySelector('.sep-mark')).toBeTruthy()
    expect(prompt.querySelector('.lot-question')?.textContent).toBe(ending)
    expect(prompt.textContent?.endsWith(ending)).toBe(true)
  })

  it('shows distinct options for varieties that repeat the grade after a middot', async () => {
    const quoteShard = release.quotes[0]!
    const [first, second] = quoteShard.quotes
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...release, quotes: [{ ...quoteShard, quotes: [
        { ...first!, variety: 'Yellow ·FAQ', grade: 'FAQ' },
        { ...second!, variety: 'Yellow', grade: 'FAQ' },
      ] }],
    } })
    history.replaceState(null, '', '#/confirm-lot')
    await openApp(hoshiarpur)
    click(find<HTMLButtonElement>('.hero-lot-change'))
    const picker = find<HTMLSelectElement>('.lot-picker select')
    const choices = [...picker.options]
    expect(choices.map(({ text }) => text).sort()).toEqual(['Radish · Yellow / FAQ', 'Radish · Yellow · FAQ / FAQ'])
    for (const label of ['Radish · Yellow / FAQ', 'Radish · Yellow · FAQ / FAQ']) {
      act(() => {
        picker.value = choices.find(({ text }) => text === label)!.value
        picker.dispatchEvent(new Event('change', { bubbles: true }))
      })
    }
    expect(loadSettings().lot).toMatchObject({ variety: 'Yellow ·FAQ', grade: 'FAQ' })
    expect(find('.hero-lot b').querySelectorAll('.sep')).toHaveLength(3)
  })

  it('opens a published selection on first visit and keeps a different saved selection', async () => {
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false, release: { ...release, catalogue: { ...release.catalogue, defaults: { ...hoshiarpur, cropId: 'carrot' } } },
    })
    await act(async () => root.render(<App />))
    expect(find('.context-chips').textContent).toContain('Carrot')
    expect(loadSettings().cropId).toBeNull()
    act(() => root.unmount())
    root = createRoot(host)
    await openApp(hoshiarpur)
    expect(find('.context-chips').textContent).toContain('Radish')
    expect(loadBundle).toHaveBeenLastCalledWith({ ...hoshiarpur, cropId: 'radish' }, expect.any(Function), false)
  })

  it('uses catalogue defaults in explicit onboarding and saves only after district choice', async () => {
    const preferred = { districtId: 'gurdaspur', cropId: 'carrot' }
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false, release: { ...release, catalogue: { ...release.catalogue, defaults: preferred } },
    })
    history.replaceState(null, '', '#/onboarding')
    await act(async () => root.render(<App />))
    click(find<HTMLButtonElement>('.onboarding button', en.next))
    expect(find('.onboarding .tile[aria-pressed="true"]').textContent).toBe('Carrot')
    expect(loadSettings().districtId).toBeNull()
    click(find<HTMLButtonElement>('.onboarding button', en.next))
    expect(find('.district-choice').textContent).toBe('Gurdaspur')
    await act(async () => find<HTMLButtonElement>('.district-choice').click())
    expect(loadSettings()).toMatchObject(preferred)
  })

  it('labels gains until the rate and both contributing fees are farmer-entered', async () => {
    const settings = loadSettings()
    await openApp({ ...hoshiarpur, trip: { ...settings.trip, rates: { tractor: 20 }, overridesByDistrict: {
      hoshiarpur: { 'pb-kalanaur': { feePct: 0 } },
    } } })
    expect(find('.hero .cost-basis').textContent).toContain(en.withExampleCosts)
    await act(async () => find<HTMLButtonElement>('button', en.edit).click())
    await act(async () => { await import('./components/TripEditor') })
    click(find<HTMLElement>('summary', en.perMandi))
    changeInput('fee-pb-tanda-urmur', '0.0')
    click(find<HTMLButtonElement>('button', en.save))
    expect(host.querySelector('.hero .cost-basis')).toBeNull()
    expect(find('.market-row').querySelector('.row-example-costs')).toBeNull()
    expect(find('.rank-list').textContent).toContain(en.withExampleCosts)
  })

  it('shows the plan’s per-quintal radish arithmetic for Kalanaur', async () => {
    history.replaceState(null, '', '#/mandi/pb-kalanaur')
    await openApp({ ...hoshiarpur, trip: { ...loadSettings().trip, loadQuintals: 10, rates: { tractor: 20 } } })
    await act(async () => { await import('./components/MandiDetail') })
    const metrics = [...host.querySelectorAll('.detail-breakdown dt')].map((label) =>
      [label.textContent, label.nextElementSibling?.textContent])
    expect(metrics).toContainEqual(['Freight/q', '₹120'])
    expect(metrics.find(([label]) => label === en.gainQ)?.[1]).toContain('+₹420/q')
  })

  it('keeps null distances out of freight and the baseline until the farmer enters a number', async () => {
    const shard = release.routes.hoshiarpur!
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...release, routes: { ...release.routes, hoshiarpur: { ...shard, routes: shard.routes.map((route) =>
        route.marketId === 'pb-tanda-urmur' ? { ...route, oneWayKm: null, method: 'unknown', destinationMethod: 'district_fallback' }
          : { ...route, destinationMethod: 'osm_town' }) } },
    } })
    await openApp(hoshiarpur)
    const tanda = find('.unranked-group .market-name strong', 'Tanda Urmur').closest('li')!
    expect(tanda.closest('section')?.getAttribute('aria-label')).toBe(en.distanceUnknown)
    expect(tanda.textContent).toContain(en.enterDistance)
    expect(tanda.textContent).toContain(en.modal)
    expect(find('.hero').textContent).toContain(en.unknownBaseline)
    expect(host.querySelector('.answer-gain')).toBeNull()
    expect(find('.rank-list').textContent).toContain(en.estimatedToTown)
    await act(async () => find<HTMLButtonElement>('button', en.edit).click())
    await act(async () => { await import('./components/TripEditor') })
    click(find<HTMLElement>('summary', en.perMandi))
    expect(find<HTMLInputElement>('#km-pb-tanda-urmur').value).toBe('')
    expect(find('#km-pb-tanda-urmur-hint').textContent).toContain(en.enterDistance)
    changeInput('km-pb-tanda-urmur', '0')
    click(find<HTMLButtonElement>('button', en.save))
    expect(find('.hero .baseline').textContent).toContain('Tanda Urmur')
    expect(find('.answer-gain')).toBeTruthy()
  })

  it.each([
    ['en', en, 'Assumed lot Radish Grade A', null],
    ['hi', hi, 'माल मूली ग्रेड A', { ...freshLot, confirmed: false }],
  ] as const)('shows the covered estimate as an assumption until the lot is confirmed (%s)', async (language, t, assumption, lot) => {
    await openApp({ ...hoshiarpur, lot, language, theme: language === 'hi' ? 'dark' : 'light' })
    const hero = find('.hero')
    expect(find('.hero h2').textContent).toBe(language === 'hi' ? 'कलानौर' : 'Kalanaur')
    expect(hero.getAttribute('data-winner')).toBe('false')
    const lotSummary = find('.hero-lot summary')
    expect(find<HTMLDetailsElement>('.hero-lot').open).toBe(false)
    expect(lotSummary.textContent).toContain(assumption)
    click(lotSummary as HTMLElement)
    expect(hero.textContent).not.toContain(t.aboveMinimum)
    expect(hero.textContent).not.toContain(t.belowMinimum)
    expect(host.querySelector('.receipt-notes')).toBeNull()

    const changeLot = find<HTMLButtonElement>('.hero button', t.changeLot)
    click(changeLot)
    expect(changeLot.getAttribute('aria-expanded')).toBe('true')
    expect(find('.hero .lot-edit').id).toBe(changeLot.getAttribute('aria-controls'))
    const focus = vi.spyOn(HTMLElement.prototype, 'focus')
    click(find<HTMLButtonElement>('.hero button', `${t.confirmShort}. ${t.confirmAssumedLot}`))
    const confirmation = find('.hero [role="status"]', t.lotConfirmed)
    expect(document.activeElement).toBe(confirmation)
    expect(focus.mock.lastCall).toEqual([{ preventScroll: true }])
    expect(changeLot.getAttribute('aria-expanded')).toBe('false')
    expect(loadSettings().lot).toEqual(freshLot)
    expect(lotSummary.textContent).toContain(t.confirmedShort)
    expect(lotSummary.textContent).not.toContain(t.assumedLot)
    expect(hero.getAttribute('data-winner')).toBe('true')
    expect(find('.hero-estimate').textContent).toBe(t.estimateTag)
    expect(find('.receipt-notes').textContent).toContain(t.aboveMinimum)
  })

  it('requires fresh confirmation when the farmer changes from a confirmed Grade A to Grade B', async () => {
    const radish = release.quotes[0]!
    const gradeB = radish.quotes.slice(0, 2).map((quote) => ({ ...quote, grade: 'Grade B' }))
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false,
      release: { ...release, quotes: [{ ...radish, quotes: [...radish.quotes, ...gradeB] }] },
    })
    await openApp({ ...hoshiarpur, lot: freshLot })
    const hero = find('.hero')
    expect(hero.getAttribute('data-winner')).toBe('true')
    click(find<HTMLButtonElement>('.hero button', en.changeLot))
    const picker = find<HTMLSelectElement>('.lot-picker select')
    act(() => {
      picker.selectedIndex = 1
      picker.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(loadSettings().lot).toMatchObject({ grade: 'Grade B', confirmed: false })
    expect(hero.getAttribute('data-winner')).toBe('false')
    expect(hero.textContent).toContain('Assumed lot Radish Grade B')
    expect(hero.textContent).not.toContain(en.aboveMinimum)
  })

  it('recovers a saved Grade A lot with the keyboard and focuses the new Grade B summary', async () => {
    const radish = release.quotes[0]!
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false,
      release: { ...release, quotes: [{ ...radish, quotes: radish.quotes.map((quote) => ({ ...quote, grade: 'Grade B' })) }] },
    })
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('.today .state-panel h2').textContent).toBe(en.noQuotes)
    const picker = find<HTMLSelectElement>('.today .state-panel .lot-picker select')
    expect(picker.selectedOptions[0]?.textContent).toContain('Grade A')
    expect(picker.selectedOptions[0]?.disabled).toBe(true)
    expect(picker.options[1]?.textContent).toContain('Grade B')
    expect(loadSettings().lot).toEqual(freshLot)

    picker.focus()
    expect(document.activeElement).toBe(picker)
    // jsdom leaves the native keyboard selection to the browser. Dispatch its resulting change.
    act(() => {
      picker.selectedIndex = 1
      picker.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(loadSettings().lot).toEqual({ ...freshLot, grade: 'Grade B', confirmed: false })
    const summary = find('.hero-lot summary')
    expect(summary.textContent).toContain('Grade B')
    expect(document.activeElement).toBe(summary)
  })

  it('preserves the saved Hoshiarpur comparison when an offline Gurdaspur switch fails', async () => {
    await openApp({ ...hoshiarpur, lot: freshLot })
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    vi.mocked(loadBundle).mockImplementation(async ({ districtId }) => {
      if (districtId === 'gurdaspur') throw new Error('Gurdaspur is not cached')
      return { release, saved: true }
    })
    await act(async () => window.dispatchEvent(new Event('offline')))
    click(find<HTMLButtonElement>('button', `Hoshiarpur, ${en.changeArea}`))
    await act(async () => {})
    click(find<HTMLButtonElement>('button', en.next))
    await act(async () => find<HTMLButtonElement>('button', 'Gurdaspur').click())
    expect(find('[role="alert"] h1').textContent).toBe(en.error)
    expect(loadSettings()).toMatchObject({ ...hoshiarpur, lot: freshLot })

    await act(async () => find<HTMLButtonElement>('[role="alert"] button', 'Back to saved comparison').click())
    expect(find('.context-chips button', `Hoshiarpur, ${en.changeArea}`).textContent).toBe('Hoshiarpur')
    await act(async () => root.unmount())
    root = createRoot(host)
    await act(async () => root.render(<StrictMode><App /></StrictMode>))
    expect(find('.context-chips button', `Hoshiarpur, ${en.changeArea}`).textContent).toBe('Hoshiarpur')
  })

  it('replaces the warm dated comparison only when the new bundle is ready', async () => {
    const cached = { ...release, manifest: { ...release.manifest, arrivalDate: '2026-11-28' } }
    let finishRefresh!: (result: Awaited<ReturnType<typeof loadBundle>>) => void
    vi.mocked(loadBundle).mockImplementation(async (_, showSaved) => {
      showSaved?.({ release: cached, saved: true })
      return new Promise((resolve) => { finishRefresh = resolve })
    })
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('.hero-tag').textContent).toBe('Yesterday’s price 28 Nov')
    expect(find('.refresh-notice p').textContent).toBe(en.savedQuotes)
    await act(async () => finishRefresh({ release, saved: false }))
    expect(find('.hero-source time').getAttribute('datetime')).toBe('2026-11-29')
    expect(host.querySelector('.refresh-notice')).toBeNull()
  })

  it('shows paise in the edited Hoshiarpur net and whole rupees for small trip totals', async () => {
    await openApp({ ...hoshiarpur, lot: freshLot })
    await act(async () => find<HTMLButtonElement>('button', en.edit).click())
    await act(async () => { await import('./components/TripEditor') })
    changeInput('load', '0.02')
    changeInput('rate', '0.020163')
    click(find<HTMLButtonElement>('button', en.save))
    expect(find('.market-amount strong').textContent).toBe('₹1,639.51/q')
    expect(find('.receipt-total dd').textContent).toBe('₹33')
    expect(find('.gain-figure').textContent).toBe('₹9')
  })

  it('keeps the exact ₹1,000 Hoshiarpur radish gain within the threshold', async () => {
    await openApp({
      ...hoshiarpur, lot: freshLot,
      trip: { ...loadSettings().trip, loadQuintals: 3.6, rates: { tractor: 20 }, minimumGainPerTrip: 1000 },
    })
    expect(find('.hero h2').textContent).toBe('Kalanaur')
    expect(find('.hero .baseline').textContent).toContain('Tanda Urmur')
    expect(find('.receipt-notes').textContent).toContain(en.belowMinimum)
    expect(find('.hero').textContent).not.toContain(en.aboveMinimum)
  })

  it('preserves language and theme changes made while a valid GPS request is pending', async () => {
    await openDistrictStep()
    click(find<HTMLButtonElement>('button', en.theme))
    click(find<HTMLButtonElement>('.language-button'))
    click(find<HTMLButtonElement>('dialog .language-tile', 'हिन्दीHindi'))
    await completeGps(75.91, 30)
    expect(loadSettings()).toMatchObject({ ...hoshiarpur, language: 'hi', theme: 'dark' })
    expect(find('h1').textContent).toBe('राम राम, शुभ संध्या')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(find('.route-strip').textContent).toContain('होशियारपुर ज़िला केंद्र')
    expect(find('.route-strip').textContent).toContain(hi.estimated)
  })

  it('keeps the district picker open when a 5 km GPS fix crosses Hoshiarpur’s western boundary', async () => {
    await openDistrictStep()
    await completeGps(75.701, 5000)
    expect(loadSettings().districtId).toBeNull()
    expect(find('h1').textContent).toBe(en.chooseDistrict)
    expect(find('[role="status"]', en.locationFallback)).toBeTruthy()
    expect(document.activeElement).toBe(find('input[type="search"]'))
    click(find<HTMLButtonElement>('button', 'Hoshiarpur'))
    expect(loadSettings().districtId).toBe('hoshiarpur')
  })

  it('labels the effective 12 km Kalanaur override as farmer-entered in the breakdown and editor', async () => {
    await openApp(hoshiarpur)
    await act(async () => find<HTMLButtonElement>('button', en.edit).click())
    await act(async () => { await import('./components/TripEditor') })
    click(find<HTMLElement>('summary', en.perMandi))
    changeInput('km-pb-kalanaur', '12')

    const fieldset = find('legend', 'Kalanaur').closest('fieldset')!
    expect(fieldset.textContent).toContain('Default 30')
    const editorOrigin = fieldset.querySelector('p.meta')?.textContent
    click(find<HTMLButtonElement>('button', en.save))

    const kalanaur = find('h3', 'Kalanaur').closest('li')!
    expect(kalanaur.querySelector('details')).toBeNull()
    expect(kalanaur.querySelector('.market-heading')?.textContent).toContain('12 km')
    await act(async () => {
      window.location.hash = kalanaur.querySelector('a')!.hash
      window.dispatchEvent(new Event('hashchange'))
      await import('./components/MandiDetail')
    })
    const labels = [find('.detail-breakdown p.meta').textContent, editorOrigin]
    expect(labels).toEqual(['One-way distance 12 km Farmer-entered distance', 'Farmer-entered distance'])
  })

  it('focuses the crop heading when leaving Today from the focused change-area button', async () => {
    await openApp(hoshiarpur)
    const changeArea = find<HTMLButtonElement>('button', `Hoshiarpur, ${en.changeArea}`)
    changeArea.focus()
    expect(document.activeElement).toBe(changeArea)
    click(changeArea)
    expect(find('h1').textContent).toBe(en.chooseCrop)
    expect(document.activeElement).toBe(find('h1'))
  })

  it('identifies the collapsed 101% Kalanaur fee and reopens its section with focus on the field', async () => {
    await openApp(hoshiarpur)
    await act(async () => find<HTMLButtonElement>('button', en.edit).click())
    await act(async () => { await import('./components/TripEditor') })
    const summary = find<HTMLElement>('summary', en.perMandi)
    click(summary)
    changeInput('fee-pb-kalanaur', '101')
    const fee = find<HTMLInputElement>('#fee-pb-kalanaur')
    expect(fee.getAttribute('aria-invalid')).toBe('true')
    click(summary)

    const details = summary.closest('details')!
    expect(details.open).toBe(false)
    expect(find<HTMLButtonElement>('button', en.save).disabled).toBe(true)
    const fixFee = find<HTMLButtonElement>('.editor-footer button', `Kalanaur ${en.feePct}`)
    click(fixFee)
    expect(details.open).toBe(true)
    expect(document.activeElement).toBe(fee)
    changeInput('fee-pb-kalanaur', '10')
    expect(find<HTMLButtonElement>('button', en.save).disabled).toBe(false)
  })

  it.each([
    ['en', en],
    ['hi', hi],
  ] as const)('uses a plain offline notice when the published data fails to load (%s)', async (language, t) => {
    vi.mocked(loadBundle).mockRejectedValue(new Error('Offline data unavailable'))
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    await openApp({ ...hoshiarpur, language })
    expect(find('[role="alert"] h1').textContent).toBe(t.error)
    expect(find('[role="alert"] p').textContent).toBe(t.errorOfflineBody)
    expect(find<HTMLButtonElement>('[role="alert"] button', t.retry)).toBeTruthy()
    expect(find('.banners .notice').textContent).toBe(language === 'en' ? 'Offline' : 'ऑफ़लाइन')
  })

  it('explains what is missing when first open has a shell but no saved prices', async () => {
    vi.mocked(loadBundle).mockRejectedValue(new Error('No saved comparison'))
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    await act(async () => root.render(<App />))
    expect(find('[role="alert"] p').textContent)
      .toBe('There are no saved prices. Connect to the internet to download them.')
  })
})

function usePublishedFixture(date: string, clock: string) {
  beforeEach(async () => {
    const published = await vi.importActual<typeof import('./lib/published')>('./lib/published')
    const fixture = new FileURL(`../fixtures/published-${date}/`, import.meta.url)
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const path = new URL(String(input)).pathname.slice(1)
      if (!path.startsWith('data/v1/') || path.includes('..')) throw new Error(`Unexpected request: ${path}`)
      return new Response(readFileSync(new FileURL(path, fixture), 'utf8'))
    })
    vi.mocked(loadBundle).mockImplementation(published.loadBundle)
    vi.setSystemTime(new Date(clock))
  })
}

describe('the published 29 November release', () => {
  usePublishedFixture('2026-11-29', '2026-11-30T00:42:00+05:30')

  it('shows the dated Ujjain soybean estimate and full gain on a first visit', async () => {
    expect(localStorage.length).toBe(0)
    await act(async () => root.render(<App />))
    expect(find('.context-chips').textContent).toMatch(/Ujjain.*Soybean/)
    expect(find('.hero h2').textContent).toBe('Gautampura')
    expect(host.querySelector('.pilot-welcome')).toBeNull()
    expect(find('.today-header').textContent?.match(/Hello, welcome/g)).toHaveLength(1)
    expect(find('.gain-figure').textContent).toBe('₹29,960')
    expect(find('.hero .cost-basis').textContent).toContain(en.withExampleCosts)
    expect(find('.route-strip').textContent).toContain('Ujjain district centre')
    expect(find('.hero-lot').textContent).toContain('Soybean')
    expect(find('.ranking-title .meta').textContent).toBe(en.afterCosts)
    expect(find('.rank-list').textContent).toContain('₹7,449/q')
    expect(find('.rank-list').textContent).toContain('+₹29,960/trip')
    expect(find('.receipt').textContent).toContain(en.exampleFee)
    expect(host.textContent).not.toContain(en.missingBaselineCosts)
    expect(host.textContent).not.toContain(en.missingCosts)
    expect(find('.hero-tag time').getAttribute('datetime')).toBe('2026-11-29')
    expect(host.querySelector('.context-strip')).toBeNull()
    expect(localStorage.length).toBe(0)
  })

  it.each([
    ['en', 'light', 'Hello, welcome', 'Comparison from older quotes'],
    ['hi', 'dark', 'नमस्ते, आपका स्वागत है', 'पिछले भावों की तुलना'],
  ] as const)('puts the returning Ujjain price after one greeting (%s, %s)', async (language, theme, greeting, headline) => {
    await openApp({ language, theme, districtId: 'mp-ujjain', cropId: 'soybean' })
    const today = find('.today')
    expect(today.querySelector('.pilot-welcome')).toBeNull()
    expect(today.textContent?.split(greeting)).toHaveLength(2)
    expect(find('.today-header h1').textContent).toBe(headline)
    const heading = find('.today-header .place-heading')
    expect(heading.nextElementSibling).toBe(find('.today-header .place-slot'))
    expect(find('.today-header .place-band').nextElementSibling?.querySelectorAll('button')).toHaveLength(3)
    expect(find('.today-header').nextElementSibling?.querySelector('.hero-money')?.textContent).toMatch(/₹[\d,]+/)
    expect(find('.hero-tag time').getAttribute('datetime')).toBe('2026-11-29')
    expect(find('.market-amount strong > small.row-unit').textContent).toBe(language === 'hi' ? hi.unitQ : en.unitQ)
    expect(document.documentElement.dataset.theme).toBe(theme)
  })

  it('requires manual distance for Dhar’s Kukshi even with example freight and fees', async () => {
    await openApp({ districtId: 'mp-dhar', cropId: 'soybean' })
    const kukshi = find('.unranked-group .market-name strong', 'Kukshi').closest('li')!
    expect(kukshi.textContent).toContain(en.enterDistance)
    expect(kukshi.textContent).toContain(en.modal)
    expect(find('.hero').textContent).toContain(en.unknownBaseline)
    expect(host.querySelector('.answer-gain, .context-strip')).toBeNull()
    await act(async () => find<HTMLButtonElement>('button', en.edit).click())
    await act(async () => { await import('./components/TripEditor') })
    click(find<HTMLElement>('summary', en.perMandi))
    const field = find('legend', 'Kukshi').closest('fieldset')!.querySelector('input')!
    expect(field.value).toBe('')
    changeInput(field.id, '12')
    click(find<HTMLButtonElement>('button', en.save))
    expect(find('.hero .cost-basis').textContent).toContain(en.withExampleCosts)
    expect(find('.hero .baseline').textContent).toContain('Dhar')
  })
})

describe('the published 30 November release', () => {
  usePublishedFixture('2026-11-30', '2026-11-30T22:20:00+05:30')

  it.each([
    ['en', en, 'Ujjain', 'Your nearest mandi pays best', '₹840 more per trip than Sailana'],
    ['hi', hi, 'Ujjain', 'पास की मंडी ही सबसे अच्छी', 'Sailana से ₹840/फेरा ज़्यादा'],
  ] as const)('names the nearest mandi and preserves its margin and alert preview in %s', async (language, t, market, title, margin) => {
    if (language === 'hi') saveSettings({ ...loadSettings(), language })
    else expect(localStorage.length).toBe(0)
    await act(async () => root.render(<App />))
    expect(find('.today-header h1').textContent).toBe(language === 'hi' ? 'नमस्ते, आपका स्वागत है' : 'Hello, welcome')
    expect(find('.hero h2').textContent).toBe(market)
    expect(find('.hero-estimate').textContent).toBe(t.estimateTag)
    expect(find('.hero-source time').getAttribute('datetime')).toBe('2026-11-30')
    expect(find('.hero-amount-block').textContent).toContain('₹7,450')
    expect(find('.nearest-answer').textContent).toContain(margin)
    expect(find('.hero .cost-basis').textContent).toContain(t.withExampleCosts)
    expect(host.querySelector('.gain-figure')).toBeNull()
    expect(loadSettings().trip.rates).toEqual({})
    expect(loadSettings().trip.overridesByDistrict).toEqual({})
    click(find<HTMLButtonElement>('.hero-lot button.primary'))
    await act(async () => {
      window.location.hash = '#/alerts'
      window.dispatchEvent(new Event('hashchange'))
      await import('./components/Alerts')
    })
    expect(find('.alert-preview').textContent).toContain(title)
    expect(find('.alert-preview').textContent).toContain(margin)
    expect(find('.alert-preview').textContent).toContain(t.exampleEstimate)
    expect(find('.alert-preview').textContent).not.toContain('₹0')
  })

  it.each([
    ['en', en, 'Indore', 'Badnawar', 'Ujjain'],
    ['hi', hi, 'इन्दौर', 'Badnawar', 'Ujjain'],
  ] as const)('groups same-lot quotes outside crop coverage and other lots separately in %s', async (language, t, indore, badnawar, ujjain) => {
    if (language === 'hi') saveSettings({ ...loadSettings(), language })
    await act(async () => root.render(<App />))
    const ranked = find('.ranking > ol')
    for (const [name, price] of [[indore, '₹7,600'], [badnawar, '₹7,488']] as const) {
      const row = find(`[aria-label="${t.outsideCropCoverage}"] .market-name strong`, name).closest('li')!
      expect(row.textContent).toContain(t.cropCoverageReason)
      expect(row.textContent).toContain(price + t.unitQ)
      expect(row.textContent).toContain(t.modal)
      expect(ranked.textContent).not.toContain(name)
    }
    const otherLots = find(`[aria-label="${t.otherLots}"]`)
    expect(otherLots.textContent).toContain(ujjain)
    const labels = [...otherLots.querySelectorAll('.market-name .meta')]
    expect(labels.find((label) => label.textContent?.endsWith('Yellow FAQ'))?.querySelectorAll('.sep')).toHaveLength(2)
    const crop = language === 'hi' ? 'सोयाबीन' : 'Soybean'
    expect(labels.find((label) => label.textContent === `${crop} Non-FAQ`)?.querySelectorAll('.sep')).toHaveLength(1)
    expect(otherLots.textContent).not.toContain('Soyabeen')
  })
})

it('shows the missing-cost reason for matching quotes with known distances', async () => {
  vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
    ...release, catalogue: { ...release.catalogue, vehicles: [] },
  } })
  await openApp(hoshiarpur)
  const group = find(`[aria-label="${en.unrankedCosts}"]`)
  expect(group.querySelectorAll('li')).toHaveLength(6)
  expect(group.textContent).toContain(en.modal)
  expect(host.querySelector('.ranking > ol')).toBeNull()
})

describe('answer-first Today', () => {
  const publishedDistrict = { districtId: 'pb-hoshiarpur' }
  const selectedIds = ['pb-tanda-urmur', 'pb-kalanaur']

  beforeEach(async () => {
  await import('./components/Onboarding')
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false,
      release: {
        ...release,
        catalogue: {
          ...release.catalogue,
          districts: release.catalogue.districts.map((district) => ({
            ...district, id: `pb-${district.id}`, neighbourIds: district.neighbourIds.map((id) => `pb-${id}`), anchor: null,
          })),
          vehicles: [{ ...release.catalogue.vehicles[0]!, id: 'tractor-trolley', ratePerVehicleKm: null }],
        },
        markets: { pb: { ...release.markets.pb!, markets: release.markets.pb!.markets.filter(({ id }) => selectedIds.includes(id))
          .map((market) => ({ ...market, channel: null, cropIds: [], feePct: null, feeSource: null, displayDistrictId: `pb-${market.displayDistrictId}` })) } },
        routes: {},
        quotes: [{ ...release.quotes[0]!, quotes: release.quotes[0]!.quotes.filter(({ marketId }) => selectedIds.includes(marketId)) }],
      },
    })
  })

  it('opens to the ₹9,200 estimate on first visit with no saved or confirmed lot', async () => {
    await act(async () => root.render(<StrictMode><App /></StrictMode>))
    expect(loadBundle).toHaveBeenCalledWith({ ...publishedDistrict, cropId: 'radish' }, expect.any(Function), true)
    expect(find('.hero h2').textContent).toContain('Kalanaur')
    expect(find('.gain-figure').textContent).toBe('₹9,200')
    expect(find('.hero').getAttribute('data-winner')).toBe('false')
    expect(find('.hero .cost-basis').textContent).toContain(en.withExampleCosts)
    expect(find('.row-example-costs').textContent).toBe(en.withExampleCosts)
    expect(find('.hero').textContent).not.toContain(en.aboveMinimum)
    expect(find('.market-amount strong').textContent).toContain('₹1,640')
    expect(find('.hero .baseline').textContent).toContain('Tanda Urmur')
    expect(find('.hero-source time').getAttribute('datetime')).toBe('2026-11-29')
    expect(host.querySelectorAll('.date-link')).toHaveLength(1)
    expect(host.querySelectorAll('.hero-lot')).toHaveLength(1)
    expect(host.querySelector('.lot-panel')).toBeNull()
    expect(host.querySelector('.rank-list details')).toBeNull()
    expect(host.querySelector('.receipt-net, .receipt-notes')).toBeNull()
    expect(loadSettings().lot).toBeNull()
  })

  it('shows excluded Hoshiarpur radish quotes without ranking them in a published release', async () => {
    const { release: legacy } = await vi.mocked(loadBundle)({ ...publishedDistrict, cropId: 'radish' })
    const releaseId = 'published-with-radish-exclusions'
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false,
      release: {
        ...legacy,
        manifest: { ...legacy.manifest, releaseId, configRevision: 'configured-exclusions' },
        markets: { pb: { ...legacy.markets.pb!, markets: legacy.markets.pb!.markets
          .map((market) => ({ ...market, channel: 'wholesale' })) } },
        routes: { 'pb-hoshiarpur': {
          schemaVersion: 1, releaseId, districtId: 'pb-hoshiarpur', anchor: null,
          routes: release.routes.hoshiarpur!.routes.filter(({ marketId }) => selectedIds.includes(marketId)),
        } },
      },
    })

    await openApp(publishedDistrict)
    expect(host.querySelector('.ranking > ol, .answer-gain, .hero .baseline')).toBeNull()
    const outsideCoverage = find(`[aria-label="${en.outsideCropCoverage}"]`)
    expect([...outsideCoverage.querySelectorAll('.market-name strong')].map((market) => market.textContent))
      .toEqual(['Tanda Urmur', 'Kalanaur'])
    expect(outsideCoverage.textContent).toContain('₹1,200')
    expect(outsideCoverage.textContent).toContain('₹1,700')
  })

  it('shows the district centre and example source in the hero route strip', async () => {
    await openApp(publishedDistrict)
    const route = find('.route-strip')
    expect(route.textContent).toContain('30 km')
    expect(route.textContent).toContain('Hoshiarpur district centre')
    expect(route.textContent).toContain(en.exampleDistance)
  })

  it('labels both example distances and retains the example label when an override is reset', async () => {
    await openApp(publishedDistrict)
    await act(async () => find<HTMLButtonElement>('button', en.edit).click())
    await act(async () => { await import('./components/TripEditor') })
    click(find<HTMLElement>('summary', en.perMandi))
    const tanda = find('legend', 'Tanda Urmur').closest('fieldset')!
    const kalanaur = find('legend', 'Kalanaur').closest('fieldset')!
    expect(tanda.textContent).toContain('Default 10 Example distance')
    expect(kalanaur.textContent).toContain('Default 30 Example distance')
    expect(kalanaur.querySelector('p.meta')?.textContent).toContain('Example distance')

    changeInput('km-pb-kalanaur', '12')
    expect(kalanaur.querySelector('p.meta')?.textContent).toBe(en.manual)
    expect(kalanaur.textContent).toContain('Default 30 Example distance')
    click(kalanaur.querySelector<HTMLButtonElement>('button[aria-label="Reset, One-way km"]')!)
    expect(find<HTMLInputElement>('#km-pb-kalanaur').value).toBe('30')
    expect(kalanaur.querySelector('p.meta')?.textContent).toContain('Example distance')
  })

  it('keeps saved estimates editable when the date rolls over, without highlighting a winner', async () => {
    vi.setSystemTime(new Date('2026-11-29T18:31:00Z'))
    await openApp(publishedDistrict)
    expect(find('.hero-tag').textContent).toBe('Yesterday’s price 29 Nov')
    expect(find('.hero').getAttribute('data-winner')).toBe('false')
    expect(find('.rank-list').textContent).toContain('+₹9,200')
    expect(find('button', en.edit)).toBeTruthy()
  })
})

describe('Today trust states', () => {
  const checkedRoute = {
    ...freshLot, baselineId: 'pb-tanda-urmur', marketId: 'pb-kalanaur',
    validatedOn: '2026-11-28', validThrough: '2026-11-30', latestArrivalIST: '09:00',
  }
  const verifiedCosts = {
    ...release,
    catalogue: { ...release.catalogue, vehicles: release.catalogue.vehicles.map((vehicle) => ({ ...vehicle, source: 'Field check' })) },
    markets: { pb: { ...release.markets.pb!, markets: release.markets.pb!.markets.map((market) => ({ ...market, feeSource: 'Field check' })) } },
  }

  it.each([
    ['confirmed and fresh', true, false, 'Today’s quotes 29 Nov', true],
    ['unconfirmed and fresh', false, false, 'Today’s quotes 29 Nov', false],
    ['confirmed and stale', true, true, 'Yesterday’s price 29 Nov', false],
    ['unconfirmed and stale', false, true, 'Yesterday’s price 29 Nov', false],
  ] as const)('shows the answer when %s and gates winner claims', async (_, confirmed, stale, tag, winner) => {
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false,
      release: { ...verifiedCosts, rules: { ...release.rules, validatedRoutes: [checkedRoute] } },
    })
    vi.setSystemTime(new Date(stale ? '2026-11-29T18:31:00Z' : '2026-11-29T02:30:00Z'))
    await openApp({ ...hoshiarpur, lot: { ...freshLot, confirmed } })
    expect(find('.hero').getAttribute('data-answer')).toBe('true')
    expect(find('.hero h2').textContent).toBe('Kalanaur')
    expect(find('.gain-figure').textContent).toBe('₹9,200')
    expect(find('.hero-tag').textContent).toBe(tag)
    expect(Boolean(host.querySelector('.harvest-note'))).toBe(winner)
    expect(Boolean(host.querySelector('.trip-advice'))).toBe(winner)
    expect(host.querySelector('.rank [aria-hidden]')?.textContent === '★').toBe(winner)
    expect(Boolean(host.querySelector('.receipt-notes')?.textContent?.includes(en.aboveMinimum))).toBe(winner)
    expect(Boolean(host.querySelector('.hero-lot button.primary'))).toBe(!confirmed)
    expect(host.querySelector('.hero-caution')).toBeNull()
    const advice = find('.hero-tag').getAttribute('aria-describedby')
    expect(advice ? document.getElementById(advice)?.textContent : null).toBe(stale ? en.checkPrices : null)
  })

  it('keeps a saved fresh-dated estimate neutral and editable', async () => {
    vi.mocked(loadBundle).mockResolvedValue({ saved: true, release: verifiedCosts })
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('.today-header h1').textContent).toBe('Saved comparison')
    expect(find('.hero-tag time').getAttribute('datetime')).toBe('2026-11-29')
    expect(find('.hero-money').textContent).toBe('₹32,800')
    expect(host.querySelector('.harvest-note')).toBeNull()
    expect(find('.trip-row button').textContent).toBe(en.edit)
  })

  it('keeps equal proceeds neutral for the same lot and load', async () => {
    const shard = verifiedCosts.quotes[0]!
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...verifiedCosts,
      quotes: [{ ...shard, quotes: shard.quotes.filter(({ marketId }) => ['pb-tanda-urmur', 'pb-kalanaur'].includes(marketId)).map((row) =>
        row.marketId === 'pb-kalanaur' && row.grade === freshLot.grade ? { ...row, min: 1240, modal: 1240, max: 1240 } : row) }],
    } })
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('.hero-estimate').textContent).toBe('Joint highest estimate')
    expect(host.querySelector('.harvest-note')).toBeNull()
    expect(find('.hero').getAttribute('data-winner')).toBe('false')
  })

  it.each(['08:11', '18:00'])('keeps the answer when the checked 09:00 arrival is out of reach at %s IST', async (time) => {
    vi.setSystemTime(new Date(`2026-11-29T${time}:00+05:30`))
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false,
      release: { ...verifiedCosts, rules: { ...release.rules, validatedRoutes: [checkedRoute] } },
    })
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('.hero h2').textContent).toBe('Kalanaur')
    expect(find('.gain-figure').textContent).toBe('₹9,200')
    expect(host.querySelector('.trip-advice')).toBeNull()
    expect(find('.hero').textContent).toContain('09:00 IST')
  })

  it('keeps a field-checked route at estimate-only when the current freight is an example', async () => {
    vi.setSystemTime(new Date('2026-11-29T02:30:00Z'))
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...verifiedCosts,
      catalogue: { ...verifiedCosts.catalogue, vehicles: verifiedCosts.catalogue.vehicles.map((vehicle) =>
        ({ ...vehicle, ratePerVehicleKm: null, source: null })) },
      rules: { ...release.rules, validatedRoutes: [checkedRoute] },
    } })
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('.hero .cost-basis').textContent).toContain(en.withExampleCosts)
    expect(find('.hero-estimate').textContent).toBe(en.estimateTag)
  })

  it('names the highest quote when the baseline has no quote', async () => {
    const quotes = release.quotes[0]!
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false,
      release: {
        ...release,
        quotes: [{ ...quotes, quotes: quotes.quotes.filter(({ marketId }) => marketId !== 'pb-tanda-urmur') }],
      },
    })
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('.hero').getAttribute('data-answer')).toBe('false')
    expect(find('.hero h2').textContent).toBe('Kalanaur')
    expect(find('.hero').textContent).toContain(en.missingBaselineQuote)
    expect(host.querySelector('.answer-gain')).toBeNull()
    expect(host.querySelector('.market-row[data-winner="true"]')).toBeNull()
  })

  it('keeps the missing nearest-mandi reason alongside a lone quote', async () => {
    const radish = release.quotes[0]!
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...release, quotes: [{
        ...radish, quotes: radish.quotes.filter(({ marketId }) => marketId === 'pb-kalanaur'),
      }],
    } })
    await openApp({ ...hoshiarpur, lot: freshLot })
    const hero = find('.hero')
    expect(hero.getAttribute('data-answer')).toBe('false')
    expect(find('.hero h2').textContent).toBe('Kalanaur')
    expect(hero.textContent).toContain('Tanda Urmur')
    expect(hero.textContent).toContain(en.singleQuote)
    expect(hero.textContent).toContain(en.missingBaselineQuote)
  })

  it('uses published rates and fees ahead of examples, and uses farmer costs ahead of both', async () => {
    const pb = verifiedCosts.markets.pb
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...verifiedCosts,
      catalogue: { ...verifiedCosts.catalogue, vehicles: verifiedCosts.catalogue.vehicles.map((vehicle) =>
        ({ ...vehicle, ratePerVehicleKm: 30 })) },
      markets: { pb: { ...pb, markets: pb.markets.map((market) => market.id === 'pb-kalanaur' ? { ...market, feePct: 10 } : market) } },
    } })
    await openApp(hoshiarpur)
    expect(find('.gain-figure').textContent).toBe('₹5,420')
    expect(host.querySelector('.hero .cost-basis')).toBeNull()
    await act(async () => find<HTMLButtonElement>('button', en.edit).click())
    await act(async () => { await import('./components/TripEditor') })
    changeInput('rate', '10')
    click(find<HTMLElement>('summary', en.perMandi))
    changeInput('fee-pb-kalanaur', '0')
    click(find<HTMLButtonElement>('button', en.save))
    expect(find('.gain-figure').textContent).toBe('₹9,600')
    expect(host.querySelector('.hero .cost-basis')).toBeNull()
  })

  it.each([['en', en], ['hi', hi]] as const)('links the Data tab to Health in %s', async (language, t) => {
    await openApp({ ...hoshiarpur, language })
    const tab = find<HTMLAnchorElement>('.bottom-nav a', t.dataNav)
    expect(tab.getAttribute('href')).toBe('#/health')
    await act(async () => { window.location.hash = '#/health'; window.dispatchEvent(new Event('hashchange')) })
    expect(tab.getAttribute('aria-current')).toBe('page')
    const languageMenu = find<HTMLButtonElement>('.topbar .language-button', `${t.languageGlyph}, ${t.language}, ${t.appSettings}`)
    expect(languageMenu.textContent).toBe(t.languageGlyph)
    click(languageMenu)
    expect(find('dialog[open] a.button', t.appSettings).getAttribute('href')).toBe('#/settings')
  })
})

describe('dated quote comparisons', () => {
  const arrivalDate = '2026-12-02'
  const currentRelease = { ...release, manifest: { ...release.manifest, arrivalDate, fetchedAt: '2026-12-02T03:39:44Z' } }
  const radish = { ...release.quotes[0]!, arrivalDate }
  const carry = { carriedForward: true, arrivalDate: '2026-11-30', fetchedAt: '2026-11-30T16:40:14Z' } as const

  beforeEach(() => vi.setSystemTime(new Date('2026-12-02T04:00:00Z')))

  it.each([['en', en], ['hi', hi]] as const)('keeps the exact lot, load and stale quote dates on All mandis (%s)', async (language, t) => {
    const priorDay = '2026-11-28'
    const releaseDay = release.manifest.arrivalDate
    const original = release.quotes[0]!
    const earlierCapture = '2026-11-28T13:05:00Z'
    vi.setSystemTime(new Date('2026-11-30T01:00:00+05:30'))
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: { ...release, quotes: [{
      ...original,
      quotes: original.quotes.filter((quote) => quote.marketId !== 'pb-dasuya')
        .map((quote) => quote.marketId === 'pb-tanda-urmur' ? { ...quote, arrivalDate: priorDay } : quote),
      carriedQuotes: [{ ...original.quotes.find((quote) => quote.marketId === 'pb-dasuya')!,
        carriedForward: true, arrivalDate: priorDay, fetchedAt: earlierCapture }],
    }] } })
    await openApp({ ...hoshiarpur, language, lot: freshLot, trip: { ...loadSettings().trip, loadQuintals: 12 } })
    const all = find<HTMLAnchorElement>('a[href="#/ranked"]')
    await act(async () => {
      history.replaceState(null, '', all.hash)
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    expect(find('.context-chips').textContent).toContain(language === 'en' ? 'Radish' : 'मूली')
    expect(find('.context-chips').textContent).toContain(t.gradeA)
    expect(find('.context-chips').textContent).toContain(`12 ${t.quintals}`)
    const freshness = find('.context-chips a[href="#/health"]')
    expect(freshness.textContent).toContain(t.stale)
    expect(freshness.querySelector('time')?.dateTime).toBe(releaseDay)
    const capture = find('.ranked-capture')
    expect(capture.textContent).toContain(t.capture)
    expect(capture.querySelector('time')?.dateTime).toBe(release.manifest.fetchedAt)
    const carried = find('.rank-list a[href="#/mandi/pb-dasuya?from=ranked"]')
    expect([...carried.querySelectorAll('time')].map((time) => time.dateTime)).toEqual([priorDay, earlierCapture])
    expect(carried.textContent).toContain(formatters(language).timestamp(earlierCapture) + ' IST')
    for (const [market, date] of [['pb-tanda-urmur', priorDay], ['pb-kalanaur', releaseDay]]) {
      const row = find(`.rank-list a[href="#/mandi/${market}?from=ranked"]`)
      expect(row.textContent).toContain(t.stale)
      expect(row.querySelector('time')?.dateTime).toBe(date)
    }
  })

  it.each([['en', en], ['hi', hi]] as const)('uses the actual date in the %s hero, ranking, and detail', async (language, t) => {
    await import('./components/MandiDetail')
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false, release: { ...currentRelease, quotes: [{
        ...radish, quotes: [], carriedQuotes: radish.quotes.map((q) => ({ ...q, ...carry })),
      }] },
    })
    await openApp({ ...hoshiarpur, language, lot: freshLot })
    expect(find('h1').textContent).toBe(language === 'hi' ? 'पिछले भावों की तुलना' : 'Comparison from older quotes')
    expect(find('.hero').getAttribute('data-stale')).toBe('true')
    expect(find('.hero').getAttribute('data-winner')).toBe('false')
    expect(find('.hero-tag').textContent).toContain(t.stale)
    expect(find('.hero-tag time').getAttribute('datetime')).toBe(carry.arrivalDate)
    expect(find('.hero-source').textContent).not.toContain(t.freshQuotes)
    expect(find('.source-info time').getAttribute('datetime')).toBe(carry.fetchedAt)
    expect(find('.rank-list .market-row').textContent).toContain(t.stale)
    expect(find('.rank-list time').getAttribute('datetime')).toBe(carry.arrivalDate)
    await act(async () => {
      history.replaceState(null, '', '#/mandi/pb-kalanaur')
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    expect(find('.detail-badges').textContent).toContain(t.stale)
    expect(find('.detail-badges time').getAttribute('datetime')).toBe(carry.arrivalDate)
    expect(find('.detail-breakdown').textContent).toContain(formatters(language).timestamp(carry.fetchedAt))
  })

  it('uses an older-quotes headline when the displayed quote is carried forward despite current coverage', async () => {
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false, release: { ...currentRelease, quotes: [{
        ...radish, quotes: radish.quotes.filter((q) => q.marketId !== 'pb-kalanaur'),
        carriedQuotes: [{ ...radish.quotes.find((q) => q.marketId === 'pb-kalanaur')!, ...carry }],
      }] },
    })
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('h1').textContent).toBe('Comparison from older quotes')
    expect(find('.hero-source').textContent).toContain(en.freshQuotes)
    expect(find('.hero h2').textContent).toBe('Kalanaur')
    expect(find('.hero-tag time').getAttribute('datetime')).toBe(carry.arrivalDate)
    expect(find('.hero').getAttribute('data-stale')).toBe('true')
    expect(find('.hero').getAttribute('data-winner')).toBe('false')
    await act(async () => {
      history.replaceState(null, '', '#/alerts')
      window.dispatchEvent(new HashChangeEvent('hashchange'))
      await import('./components/Alerts')
    })
    expect(host.textContent).toContain(en.alertNoCurrentGain)
  })

  it.each([
    ['en', en, 'light', 'Kalanaur', 'Tanda Urmur'],
    ['hi', hi, 'dark', 'कलानौर', 'टांडा उरमुड़'],
  ] as const)('shows each quote and capture date beside its estimate in the %s comparison', async (language, t, theme, leader, nearest) => {
    const [tanda, kalanaur] = radish.quotes
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: { ...currentRelease, quotes: [{
      ...radish, quotes: [kalanaur!], carriedQuotes: [{ ...tanda!, ...carry }],
    }] } })
    await openApp({ ...hoshiarpur, language, theme, lot: freshLot })
    const rows = [...host.querySelectorAll('.hero .compare-row')]
    expect(rows).toHaveLength(2)
    for (const [row, name, quote, capture] of [
      [rows[0]!, leader, arrivalDate, currentRelease.manifest.fetchedAt],
      [rows[1]!, nearest, carry.arrivalDate, carry.fetchedAt],
    ] as const) {
      expect(row.textContent).toContain(name)
      const times = [...row.querySelectorAll('time')]
      expect(times.map((time) => time.dateTime)).toEqual([quote, capture])
      const label = times[1]!.parentElement
      expect(label?.textContent).toContain(t.capture)
      expect(label?.textContent).toContain(formatters(language).timestamp(capture) + ' IST')
    }
  })

  it.each([
    ['en', en, 'light', 'Tanda Urmur', 'Kalanaur'],
    ['hi', hi, 'dark', 'टांडा उरमुड़', 'कलानौर'],
  ] as const)('dates the carried runner-up beside the %s hero margin', async (language, t, theme, nearest, runnerUp) => {
    const [tanda, kalanaur] = radish.quotes
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false, release: { ...currentRelease, quotes: [{
        ...radish, quotes: [tanda!], carriedQuotes: [{ ...kalanaur!, ...carry, min: 1000, modal: 1100, max: 1200 }],
      }] },
    })
    await openApp({ ...hoshiarpur, lot: freshLot, language, theme })
    expect(find('h1').textContent).toBe(language === 'hi' ? 'तुलना में पुराने भाव भी हैं' : 'Comparison includes older quotes')
    expect(find('.hero-source').textContent).toContain(t.freshQuotes)
    expect(find('.hero h2').textContent).toBe(nearest)
    expect(find('.hero').getAttribute('data-winner')).toBe('false')
    const date = find('time[datetime="2026-11-30"]')
    const margin = date.closest('.nearest-answer p')
    expect(margin?.textContent).toContain(runnerUp)
    expect(margin?.textContent).toContain(t.datedEstimate)
    expect(date.textContent).toBe(formatters(language).shortDate(carry.arrivalDate))
    expect(margin?.querySelector(`time[datetime="${carry.fetchedAt}"]`)?.textContent)
      .toBe(formatters(language).timestamp(carry.fetchedAt) + ' IST')
    expect(find(`.nearest-answer > .meta time[datetime="${currentRelease.manifest.fetchedAt}"]`).textContent)
      .toBe(formatters(language).timestamp(currentRelease.manifest.fetchedAt) + ' IST')
    expect(find('.rank-list .market-row:nth-child(2)').textContent).toContain(t.stale)
  })

  it('defaults to two farmer-routed Grade B mandis over one published Grade A route', async () => {
    const [tanda, kalanaur, dasuya] = radish.quotes
    const routeShard = release.routes.hoshiarpur!
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false, release: {
        ...currentRelease, manifest: { ...currentRelease.manifest, releaseId: 'synthetic-distances' },
        quotes: [{ ...radish, quotes: [tanda!, { ...kalanaur!, grade: 'Grade B' }, { ...dasuya!, grade: 'Grade B' }] }],
        routes: { hoshiarpur: { ...routeShard, routes: routeShard.routes.map((route) =>
          route.marketId === tanda!.marketId ? route : { ...route, oneWayKm: null, method: 'unknown' }) } },
      },
    })
    await openApp({ ...hoshiarpur, lot: null, trip: {
      ...loadSettings().trip,
      overridesByDistrict: { hoshiarpur: { 'pb-kalanaur': { oneWayKm: 0 }, 'pb-dasuya': { oneWayKm: 25 } } },
    } })
    expect(find('.hero-lot b').textContent).toContain('Grade B')
    expect([...host.querySelectorAll('ol.rank-list .market-name h3')].map((node) => node.textContent))
      .toEqual(['Kalanaur', 'Dasuya'])
  })

  it('shows the last observed date and opens a nearby crop in one tap', async () => {
    const published = { ...currentRelease, catalogue: { ...release.catalogue, defaults: { ...hoshiarpur, cropId: 'radish' } } }
    const carrot = { ...release.quotes[1]!, arrivalDate }
    vi.mocked(loadBundle).mockImplementation(async ({ cropId }) => ({
      saved: false, release: { ...published, quotes: [cropId === 'carrot' ? carrot
        : { ...radish, quotes: [], lastQuoteDate: '2026-11-22', availableCropIds: ['carrot'] }] },
    }))
    await act(async () => root.render(<App />))
    expect(find('.today-header h1').textContent).toBe(en.savedHeadline)
    expect(find('.state-panel').textContent).toContain('Last nearby quote for Radish')
    expect(find('.state-panel time').getAttribute('datetime')).toBe('2026-11-22')
    expect(host.textContent).not.toContain(en.freshQuotes)
    await act(async () => find<HTMLButtonElement>('.state-panel button.chip', 'Carrot').click())
    expect(loadBundle).toHaveBeenLastCalledWith({ ...hoshiarpur, cropId: 'carrot' }, expect.any(Function), false)
    expect(find('.context-chips').textContent).toContain('Carrot')
    expect(find('.rank-list .market-row')).toBeTruthy()
    expect(loadSettings()).toMatchObject({ ...hoshiarpur, cropId: 'carrot' })
  })
})

describe('review fix pass', () => {
  it('ships a styled logo and hero skeleton before the entry module, with system text', () => {
    const page = readFileSync(new FileURL('../index.html', import.meta.url), 'utf8')
    const document = new DOMParser().parseFromString(page, 'text/html')
    const splash = document.querySelector('#root .startup')!
    expect(splash.querySelector('img')?.getAttribute('src')).toBe(document.querySelector('link[rel="icon"]')?.getAttribute('href'))
    expect(splash.querySelector('.startup-hero')).toBeTruthy()
    expect(document.querySelector('style')?.textContent).toContain('.startup-hero')
    expect(splash.compareDocumentPosition(document.querySelector('script[type="module"]')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    const styles = readFileSync(new FileURL('./styles.css', import.meta.url), 'utf8')
    expect(styles).toMatch(/--app-font:[^;]*system-ui/)
    expect(document.querySelector('link[as=font]')).toBeNull()
  })

  it('starts light on a dark phone and persists an explicit choice', async () => {
    vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener() {}, removeEventListener() {} }))
    expect(loadSettings().theme).toBe('light')
    await openApp(hoshiarpur)
    expect(document.documentElement.dataset.theme).toBe('light')
    click(find<HTMLButtonElement>('.topbar button', en.theme))
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(loadSettings().theme).toBe('dark')
  })

  it.each(['#/', '#/map', '#/alerts', '#/health'])('renders one shared app header on %s', async (route) => {
    history.replaceState(null, '', route)
    await openApp({ ...hoshiarpur, language: 'hi' })
    await act(async () => { await Promise.all([import('./components/MarketMap'), import('./components/Alerts'), import('./components/Health')]) })
    expect(host.querySelectorAll('.topbar')).toHaveLength(1)
    expect(find('.topbar .logo img').getAttribute('alt')).toBe(hi.brand)
    expect(find('.topbar .language-button').textContent).toBe('हिं')
    expect(find('.topbar button', hi.theme)).toBeTruthy()
    expect(find('main h1').closest('main')).toBeTruthy()
    const textSize = find<HTMLButtonElement>('.topbar button', `A+, ${hi.textSize}`)
    expect(textSize.textContent).toBe('A+')
    expect(textSize.getAttribute('aria-pressed')).toBe('false')
    click(textSize)
    click(textSize)
    expect(textSize.getAttribute('aria-pressed')).toBe('true')
    expect(document.documentElement.dataset.textScale).toBe('130')
  })

  it('shows a supported install banner once and remembers dismissal on reload', async () => {
    await openApp(hoshiarpur)
    const offer = () => {
      const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), { prompt: vi.fn() })
      act(() => window.dispatchEvent(event))
      expect(event.defaultPrevented).toBe(true)
    }
    expect(host.querySelector('.install-banner')).toBeNull()
    offer()
    offer()
    expect(host.querySelectorAll('.install-banner')).toHaveLength(1)
    click(find<HTMLButtonElement>('.install-banner button', en.dismissInstall))
    await act(async () => root.unmount())
    root = createRoot(host)
    await openApp(hoshiarpur)
    offer()
    expect(host.querySelector('.install-banner')).toBeNull()
  })

  it.each([['en', en], ['hi', hi]] as const)('keeps manual installation available in Settings (%s)', async (language, t) => {
    history.replaceState(null, '', '#/settings')
    localStorage.setItem('mandi-pulse.install-dismissed', '1')
    await openApp({ ...hoshiarpur, language })
    await act(async () => { await import('./components/SettingsScreen') })
    expect(find('.settings-screen').textContent).toContain(t.installSafari)
    expect(find('.settings-screen').textContent).toContain(t.installOther)
    expect(host.querySelector('.install-banner')).toBeNull()
  })

  it('opens the compact sources and assumptions from the dated footer', async () => {
    vi.setSystemTime(new Date('2026-11-30T00:00:00+05:30'))
    await openApp(hoshiarpur)
    const button = find<HTMLButtonElement>('.data-note button')
    const time = formatters('en').shortTimestamp(release.manifest.fetchedAt)
    const source = find<HTMLAnchorElement>('.data-note a')
    expect(source.getAttribute('href')).toBe('#/about')
    expect(source.textContent).toContain(time)
    expect(source.textContent).toContain(en.sourceShort)
    expect(button.textContent).toContain(en.howCalculated)
    expect(button.textContent).not.toContain(en.unitExplained)
    button.focus()
    click(button)
    const dialog = find('dialog[open]')
    for (const text of [en.capture, 'Agmarknet', en.checkPrices, 'Tanda Urmur', '10 km', en.estimated, en.rateNote, en.unitExplained]) {
      expect(dialog.textContent).toContain(text)
    }
    expect(dialog.querySelector(`time[datetime="${release.manifest.fetchedAt}"]`)).toBeTruthy()
    click(find<HTMLButtonElement>('dialog button', en.close))
    expect(host.querySelector('dialog')).toBeNull()
    expect(document.activeElement).toBe(button)
  })

  it('dismisses the centered assumptions sheet from its lower backdrop', async () => {
    await openApp(hoshiarpur)
    const trigger = find<HTMLButtonElement>('.data-note button')
    trigger.focus()
    click(trigger)
    const sheet = find<HTMLDialogElement>('dialog.detail-sheet[open]')
    vi.spyOn(sheet, 'getBoundingClientRect').mockReturnValue({ left: 300, right: 900, top: 200, bottom: 500 } as DOMRect)
    const clickAt = (clientY: number) => act(() => {
      sheet.dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: 600, clientY }))
    })
    clickAt(350)
    expect(sheet.open).toBe(true)
    clickAt(510)
    expect(host.querySelector('dialog.detail-sheet')).toBeNull()
    expect(document.activeElement).toBe(trigger)
  })

  it('shows the friendly Map fallback and keeps the ranked links when the anchor is missing', async () => {
    history.replaceState(null, '', '#/map')
    vi.mocked(loadBundle).mockResolvedValue({
      saved: false,
      release: { ...release, catalogue: {
        ...release.catalogue,
        districts: release.catalogue.districts.map((district) => ({ ...district, anchor: null })),
      } },
    })
    await openApp(hoshiarpur)
    await act(async () => { await import('./components/MarketMap') })
    expect(find('.map-screen .notice').textContent).toBe(en.mapNoAnchor)
    expect(host.querySelector('.schematic-map')).toBeNull()
    expect(find('.rank-list a').getAttribute('href')).toMatch(/\?from=map$/)
  })

  it('shows reference rings and credited pins without invented geography on the compact map', async () => {
    const geographyAttribution = { text: '© OpenStreetMap contributors', licence: 'ODbL 1.0', url: 'https://www.openstreetmap.org/copyright' }
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: query === '(min-width: 880px)', addEventListener() {}, removeEventListener() {},
    }))
    vi.stubGlobal('IntersectionObserver', undefined)
    vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 404 })))
    vi.spyOn(HTMLElement.prototype, 'getClientRects').mockReturnValue([{ width: 500, height: 320 }] as unknown as DOMRectList)
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...release, catalogue: { ...release.catalogue, geographyAttribution },
    } })
    await openApp({ ...hoshiarpur, lot: freshLot })
    await vi.waitFor(() => expect(host.querySelector('.compact-map-link')).toBeTruthy())
    const preview = find('.compact-map-link')
    expect(preview.querySelector('.map-ring')).toBeTruthy()
    expect(preview.querySelector('.pin-anchor')).toBeTruthy()
    expect(preview.querySelector('.map-river, .map-roads')).toBeNull()
    const credit = find<HTMLAnchorElement>('.compact-map-link + a.map-attribution')
    expect(credit.href).toBe(geographyAttribution.url)
    expect(credit.textContent).toContain(geographyAttribution.text)
    expect(credit.textContent).toContain(geographyAttribution.licence)
  })

  it.each([['en', en], ['hi', hi]] as const)('explains the alert gate and leads to lot confirmation (%s)', async (language, t) => {
    history.replaceState(null, '', '#/alerts')
    await openApp({ ...hoshiarpur, language })
    await act(async () => { await import('./components/Alerts') })
    expect(find('.alert-preview p').textContent).toBe(fill(t.alertEligibility, { minimum: '₹1,000' }))
    const confirm = find<HTMLAnchorElement>('.alert-preview a', t.alertConfirmLot)
    await act(async () => { window.location.hash = confirm.hash; window.dispatchEvent(new Event('hashchange')) })
    expect(document.activeElement).toBe(find('.hero-lot button.primary'))
  })

  it('labels the farmer-entered distance in the hero route strip', async () => {
    await openApp({ ...hoshiarpur, trip: { ...loadSettings().trip, overridesByDistrict: { hoshiarpur: { 'pb-kalanaur': { oneWayKm: 12 } } } } })
    const route = find('.route-strip')
    expect(route.textContent).toContain('12 km')
    expect(route.textContent).toContain(en.manual)
    expect(route.textContent).not.toContain('Hoshiarpur district centre')
  })

  it('explains that a ₹1,000 gain fails a ₹1,000 alert minimum and clears the reason below it', async () => {
    history.replaceState(null, '', '#/alerts')
    await openApp({ ...hoshiarpur, lot: freshLot, trip: { ...loadSettings().trip, loadQuintals: 3.6 } })
    await act(async () => { await import('./components/Alerts') })
    expect(find('.alert-preview').textContent).toContain('estimated ₹1,000 more')
    expect(find('.alert-preview').textContent).toContain('Gain must exceed ₹1,000 per trip')
    changeInput('alert-threshold', '999.99')
    expect(loadSettings().trip.minimumGainPerTrip).toBe(999.99)
    expect(find('.alert-preview').textContent).not.toContain('Gain must exceed')
  })

  it('distinguishes a genuine zero alert gain from missing comparison inputs', async () => {
    history.replaceState(null, '', '#/alerts')
    const trip = { ...loadSettings().trip, loadQuintals: 1, rates: { tractor: 20 } }
    await openApp({ ...hoshiarpur, lot: freshLot, trip })
    expect(find('.alert-preview').textContent).toContain(en.nearestBest)
    expect(find('.alert-preview').textContent).not.toContain('₹0')
    act(() => root.unmount())
    root = createRoot(host)
    const routes = release.routes.hoshiarpur!
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: { ...release, routes: {
      hoshiarpur: { ...routes, routes: routes.routes.map((route) => ({ ...route, oneWayKm: null })) },
    } } })
    await openApp({ ...hoshiarpur, lot: freshLot, trip })
    expect(find('.alert-preview').textContent).toContain(en.alertNoCurrentGain)
  })

  it('shows a tie with the next mandi without animating a zero gain', async () => {
    const quoteShard = release.quotes[0]!
    vi.mocked(loadBundle).mockResolvedValue({ saved: false, release: {
      ...release, quotes: [{ ...quoteShard, quotes: quoteShard.quotes.filter(
        ({ marketId }) => marketId === 'pb-tanda-urmur' || marketId === 'pb-kalanaur',
      ) }],
    } })
    await openApp({ ...hoshiarpur, lot: freshLot, trip: { ...loadSettings().trip, loadQuintals: 1.6 } })
    expect(find('.hero h2').textContent).toBe('Tanda Urmur')
    expect(find('.nearest-answer').textContent).toContain('Same estimated proceeds as Kalanaur')
    expect(host.querySelector('.gain-figure')).toBeNull()
  })

  it.each([['en', en], ['hi', hi]] as const)('allows local alert edits with no cached quotes (%s)', async (language, t) => {
    history.replaceState(null, '', '#/alerts')
    vi.mocked(loadBundle).mockRejectedValue(new Error('Offline data unavailable'))
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    await openApp({ ...hoshiarpur, language })
    await act(async () => { await import('./components/Alerts') })
    expect(find('.alert-screen h1').textContent).toBe(t.alertTitle)
    expect(find('.alert-preview').textContent).toContain(t.errorOfflineBody)
    click(find<HTMLButtonElement>('[role="switch"]'))
    changeInput('alert-threshold', '1500')
    expect(loadSettings()).toMatchObject({ alertWhenPays: false, trip: { minimumGainPerTrip: 1500 } })
  })

  it('opens a focused no-quote detail sheet when voice selects Kalanaur for carrot', async () => {
    const speech = recogniseSpeech()
    try {
      await openApp({ ...hoshiarpur, cropId: 'carrot' })
      await act(async () => find<HTMLButtonElement>('.nav-mic').click())
      speech.say('Kalanaur')
      await act(async () => find<HTMLButtonElement>('.voice-answer .primary').click())
      await act(async () => { await import('./components/MandiDetail') })
      expect(window.location.hash).toBe('#/mandi/pb-kalanaur')
      const sheet = find('dialog.detail-sheet[open]')
      expect(sheet.textContent).toContain('Kalanaur')
      expect(sheet.textContent).toContain(en.noQuotes)
      expect(document.activeElement).toBe(sheet.querySelector('h1'))
      await act(async () => {
        find<HTMLButtonElement>('dialog button', en.close).click()
        window.dispatchEvent(new Event('hashchange'))
      })
      expect(window.location.hash).toBe('#/')
      expect(host.querySelector('dialog[open]')).toBeNull()
      expect(document.activeElement).toBe(find('.today-header h1'))
    } finally {
      vi.stubGlobal('SpeechRecognition', undefined)
    }
  })

  it('waits for the crop catalogue before matching Radish on a fresh Data visit', async () => {
    history.replaceState(null, '', '#/health')
    const speech = recogniseSpeech()
    let resolveCatalogue!: (catalogue: typeof release.catalogue) => void
    vi.mocked(loadCatalogue).mockReturnValue(new Promise((resolve) => { resolveCatalogue = resolve }))
    vi.mocked(loadHealth).mockResolvedValue({ manifest: release.manifest, retrievedAt: Date.now(), saved: false, report: {
      schemaVersion: 1, status: 'ok', attemptedAt: release.manifest.fetchedAt, targetDate: release.manifest.arrivalDate,
      sourceUpdatedAt: null, nextAttemptAt: '2026-11-30T01:45:00Z', expectedRows: 9, receivedRows: 9,
      lastComplete: null, quality: null, coverage: [], missingDates: [], reason: null,
    } })
    try {
      await openApp(hoshiarpur)
      await act(async () => { await import('./components/Health') })
      const mic = find<HTMLButtonElement>('.nav-mic')
      click(mic)
      expect(speech.start).not.toHaveBeenCalled()
      expect(loadCatalogue).toHaveBeenCalledWith(release.manifest)
      expect(loadBundle).not.toHaveBeenCalled()
      await act(async () => resolveCatalogue(release.catalogue))
      await act(async () => mic.click())
      expect(speech.start).toHaveBeenCalledOnce()
      speech.say('Radish')
      expect(find('.voice-transcript').textContent).toContain('Radish')
      await act(async () => find<HTMLButtonElement>('.voice-answer .primary').click())
      expect(window.location.hash).toBe('#/')
    } finally {
      vi.stubGlobal('SpeechRecognition', undefined)
    }
  })

  it.each(['light', 'dark'] as const)('gives the winning Map pin 4.5:1 contrast (%s)', async (theme) => {
    history.replaceState(null, '', '#/map')
    await openApp({ ...hoshiarpur, lot: freshLot, theme })
    await act(async () => { await import('./components/MarketMap') })
    const pin = find('.map-pin[data-winner="true"]')
    expect(pin.getAttribute('aria-label')).toContain('Kalanaur')
    expect(pin.textContent).toBe('1')
    const baseStyles = readFileSync(new FileURL('./styles.css', import.meta.url), 'utf8')
    const mapStyles = readFileSync(new FileURL('./components/MarketMap.css', import.meta.url), 'utf8')
    const style = document.createElement('style')
    // jsdom does not resolve var() for computed color. Use the production hex tokens in the test sheet.
    const palette = theme === 'dark' ? baseStyles.slice(baseStyles.indexOf(':root[data-theme="dark"]')) : baseStyles
    style.textContent = mapStyles.slice(mapStyles.indexOf('.map-pin {'), mapStyles.indexOf('.map-pin:focus-visible'))
      .replace(/var\((--[\w-]+)\)/g, (original, token: string) => palette.match(new RegExp(`${token}: (#[\\da-f]+)`, 'i'))?.[1] ?? original)
    document.head.append(style)
    try {
      const luminance = (color: string) => (color.match(/\d+/g) ?? []).slice(0, 3).reduce((total, channel, index) => {
        const fraction = Number(channel) / 255
        return total + [0.2126, 0.7152, 0.0722][index]! * (fraction <= .04045 ? fraction / 12.92 : ((fraction + .055) / 1.055) ** 2.4)
      }, 0)
      const foreground = getComputedStyle(pin.querySelector('span')!).color
      const background = getComputedStyle(pin).backgroundColor
      const light = luminance(foreground)
      const dark = luminance(background)
      expect((Math.max(light, dark) + .05) / (Math.min(light, dark) + .05), `${foreground} on ${background}`).toBeGreaterThanOrEqual(4.5)
    } finally { style.remove() }
  })
})

describe('v10 app screens', () => {
  it.each([
    ['en', en, 'Good evening'],
    ['hi', hi, 'राम राम, शुभ संध्या'],
  ] as const)('shows the IST greeting and labels the estimated lot while its controls are collapsed (%s)', async (language, t, greeting) => {
    await openApp({ ...hoshiarpur, language })
    expect(find('.today-greeting h1').textContent).toBe(greeting)
    expect(find('.hero-tag time').getAttribute('datetime')).toBe('2026-11-29')
    expect(find('.context-chips').textContent).not.toContain(t.gradeA)
    expect(find('.context-chips .voice-invite').textContent).toBe(t.speak)
    expect(find<HTMLDetailsElement>('.crop-details').open).toBe(false)
    expect(find('.crop-details summary').textContent).toContain(t.gradeA)
    expect(find('.crop-details summary').textContent).toContain(t.assumedLot)
  })

  it('shows the decimal engine totals and deductions in the receipt', async () => {
    const trip = { ...loadSettings().trip, loadQuintals: 11.25, rates: { tractor: 22.5 } }
    const comparison = compareTrips(release.markets.pb!.markets.map((market) => ({
      mandiId: market.id,
      feePct: market.feePct,
      oneWayKm: release.routes.hoshiarpur!.routes.find(({ marketId }) => marketId === market.id)!.oneWayKm,
      modalPerQuintal: release.quotes[0]!.quotes.find(({ marketId }) => marketId === market.id)!.modal,
    })), { ...trip, ratePerVehicleKm: trip.rates.tractor }, { fresh: true, lotConfirmed: true })
    const expected = comparison.best!
    const format = formatters('en')
    await openApp({ ...hoshiarpur, lot: freshLot, trip })
    expect(find('.receipt-total dd').textContent).toBe(format.rupees(expected.netPerTrip, 0))
    expect(find('.receipt-compare div:last-child strong').textContent).toBe(
      format.rupees(comparison.ranked.find(({ mandiId }) => mandiId === comparison.baselineId)!.netPerTrip, 0),
    )
    expect([...host.querySelectorAll('.receipt-deduction dd')].map((entry) => entry.textContent)).toEqual([
      `− ${format.rupees(expected.freightPerQuintal)}/q`, `− ${format.rupees(expected.feePerQuintal)}/q`,
    ])
    const accordion = find<HTMLButtonElement>('.receipt-toggle')
    expect(accordion.getAttribute('aria-expanded')).toBe('false')
    click(accordion)
    expect(accordion.getAttribute('aria-expanded')).toBe('true')
    click(accordion)
    expect(accordion.getAttribute('aria-expanded')).toBe('false')
  })

  it('offers the crop picker with an explanation when speech is unsupported', async () => {
    await openApp(hoshiarpur)
    await act(async () => find<HTMLButtonElement>('.nav-mic').click())
    expect(find('h1').textContent).toBe(en.chooseCrop)
    expect(find('.onboarding [role="status"]').textContent).toBe(en.voiceUnsupported)
    expect(host.querySelector('.voice-overlay')).toBeNull()
    expect(loadSettings().districtId).toBe(hoshiarpur.districtId)
  })

  it('confirms a Hindi transcript before switching to the configured crop', async () => {
    let recognition: {
      lang: string
      onresult: null | ((event: { results: { 0: { transcript: string }; isFinal: boolean }[] }) => void)
      onerror: null | ((event: { error: string }) => void)
    }
    class Recognizer {
      lang = ''
      onresult = null
      onerror = null
      start() {}
      abort() {}
    }
    vi.stubGlobal('SpeechRecognition', function () {
      recognition = new Recognizer()
      return recognition
    })
    try {
      await openApp({ ...hoshiarpur, language: 'hi' })
      await act(async () => find<HTMLButtonElement>('.nav-mic').click())
      expect(recognition!.lang).toBe('hi-IN')
      act(() => recognition!.onresult?.({ results: [{ 0: { transcript: 'आज गाजर कहाँ बेचूँ?' }, isFinal: true }] }))
      expect(find('.voice-transcript').textContent).toContain('गाजर')
      expect(loadSettings().cropId).toBe('radish')
      await act(async () => find<HTMLButtonElement>('.voice-answer .primary').click())
      expect(loadSettings().cropId).toBe('carrot')
      expect(host.querySelector('.voice-overlay')).toBeNull()
      expect(find('.context-chips').textContent).toContain('गाजर')

      await act(async () => find<HTMLButtonElement>('.nav-mic').click())
      await act(async () => recognition!.onerror?.({ error: 'not-allowed' }))
      expect(find('.onboarding [role="status"]').textContent).toBe(hi.voiceDenied)
      expect(loadSettings().cropId).toBe('carrot')
    } finally {
      vi.stubGlobal('SpeechRecognition', undefined)
    }
  })

  it.each(['#/settings', '#/onboarding'])('shows ten language choices and enables only Hindi and English (%s)', async (route) => {
    history.replaceState(null, '', route)
    await openApp(hoshiarpur)
    await act(async () => { await import('./components/SettingsScreen') })
    const buttons = [...host.querySelectorAll<HTMLButtonElement>('.language-grid button')]
    expect(buttons).toHaveLength(10)
    expect(buttons.filter((button) => !button.disabled).map((button) => button.querySelector('b')?.lang)).toEqual(['hi', 'en'])
    expect(buttons.filter((button) => button.disabled).every((button) => button.textContent?.includes(en.comingSoon))).toBe(true)
  })

  it('renders the final gain immediately when reduced motion is enabled', async () => {
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: query === '(prefers-reduced-motion: reduce)', addEventListener() {}, removeEventListener() {},
    }))
    await openApp({ ...hoshiarpur, lot: freshLot })
    expect(find('.gain-figure').textContent).toBe('₹9,200')
    expect(find('.hero-money').textContent).toBe('₹32,800')
  })
})

describe('About and data', () => {
  it('does not start speech recognition on direct About entry without a catalogue', async () => {
    const speech = recogniseSpeech()
    history.replaceState(null, '', '#/about')
    await import('./components/About')
    await act(async () => root.render(<App />))
    const microphone = find<HTMLButtonElement>('button.nav-mic', en.speak)
    expect(microphone.disabled).toBe(true)
    click(microphone)
    expect(speech.start).not.toHaveBeenCalled()
  })

  it.each([[en, 'light', true], [hi, 'dark', false]] as const)(
    'opens directly before onboarding with localized links, focus and release metadata', async (t, theme, online) => {
      vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(online)
      if (t === hi) saveSettings({ ...loadSettings(), language: 'hi', theme })
      expect(loadSettings().districtId).toBeNull()
      history.replaceState(null, '', '#/about')
      await import('./components/About')
      await act(async () => root.render(<StrictMode><App /></StrictMode>))

      expect(document.documentElement.dataset.theme).toBe(theme)
      expect(document.activeElement).toBe(find('h1', t.about))
      expect(loadAboutManifest).toHaveBeenCalledWith(!online)
      expect(loadBundle).not.toHaveBeenCalled()
      const screen = find('.about')
      expect(screen.textContent).toContain(t.voicePrivacy)
      expect(screen.textContent).toContain(release.manifest.releaseId)
      expect(screen.querySelector(`time[datetime="${release.manifest.fetchedAt}"]`)).toBeTruthy()
      const links = screen.querySelectorAll<HTMLAnchorElement>('a[href^="https://"]')
      expect(links).toHaveLength(6)
      for (const link of links) {
        expect(link.target).toBe('_blank')
        expect(link.rel).toBe('noopener noreferrer')
      }
      expect([...screen.querySelectorAll('a[href*="font-licenses/"]')]).toHaveLength(2)
      expect(screen.querySelector('button')?.disabled).toBe(false)
    },
  )

  it.each([
    [en, 'Your privacy', 'Tapping directions opens Google Maps. It receives the mandi’s name or location and follows Google’s own privacy policy. Mandi Pulse never sends your location to Google Maps.', 'Where prices come from', 'App build'],
    [hi, 'आपकी निजता', 'रास्ता देखने का बटन दबाने पर Google Maps खुलता है। उसे मंडी का नाम या उसकी जगह मिलती है और वहाँ Google की अपनी निजता नीति लागू होती है। मंडी पल्स आपकी जगह Google Maps को नहीं भेजता।', 'भाव कहाँ से आते हैं', 'ऐप का संस्करण'],
  ] as const)('shows directions privacy, the official dataset title and one release ID (%#)', async (t, privacy, directions, prices, build) => {
    saveSettings({ ...loadSettings(), language: t === hi ? 'hi' : 'en' })
    history.replaceState(null, '', '#/about')
    await import('./components/About')
    await act(async () => root.render(<App />))

    expect.soft(find('h2', privacy).parentElement?.textContent).toContain(directions)
    const dataset = find('a[href="https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi"]')
    expect.soft(dataset.querySelector('[lang="en"]')?.textContent).toBe('Current Daily Price of Various Commodities from Various Markets (Mandi)')
    const provenance = find('h2', prices).parentElement
    expect.soft(provenance?.querySelector('code')?.textContent).toBe(release.manifest.releaseId)
    expect.soft([...host.querySelectorAll('.about code')].map((code) => code.textContent)).toEqual([release.manifest.releaseId, __APP_BUILD__])
    expect(find('dt', build).nextElementSibling?.textContent).toBe(__APP_BUILD__)
  })

  it.each(['Cancel', 'Escape', 'backdrop'])('keeps data and restores trigger focus after %s', async (method) => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    localStorage.setItem('mandi-pulse.install-dismissed', '1')
    history.replaceState(null, '', '#/about')
    await import('./components/About')
    await act(async () => root.render(<App />))
    const clear = find<HTMLButtonElement>('.about button')
    click(clear)
    const dialog = find<HTMLDialogElement>('dialog[open]')
    const cancel = find<HTMLButtonElement>('dialog button', en.cancel)
    expect(document.getElementById(dialog.getAttribute('aria-labelledby')!)).toBeTruthy()
    expect(document.getElementById(dialog.getAttribute('aria-describedby')!)?.textContent).toMatch(/saved prices.*app stays/i)
    expect(document.activeElement).toBe(cancel)
    if (method === 'Cancel') click(cancel)
    if (method === 'Escape') act(() => dialog.dispatchEvent(new Event('cancel', { cancelable: true })))
    if (method === 'backdrop') act(() => dialog.dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: -1 })))
    expect(host.querySelector('dialog[open]')).toBeNull()
    expect(document.activeElement).toBe(clear)
    expect(confirm).not.toHaveBeenCalled()
    expect(localStorage.getItem('mandi-pulse.install-dismissed')).toBe('1')
    expect(location.hash).toBe('#/about')
  })

  it('reports a refused offline reset and lets the farmer retry', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    const remove = vi.fn().mockRejectedValue(new Error('Cache deletion refused'))
    Object.defineProperty(window, 'caches', { configurable: true, value: { delete: remove } })
    try {
      localStorage.setItem('mandi-pulse.install-dismissed', '1')
      history.replaceState(null, '', '#/about')
      await import('./components/About')
      await act(async () => root.render(<App />))
      const trigger = find<HTMLButtonElement>('.about button')
      click(trigger)
      await act(async () => find<HTMLButtonElement>('dialog button', 'Clear phone data').click())

      expect(remove).toHaveBeenCalledWith('mandi-pulse-validated-v1')
      expect(find('.about [role="alert"]').textContent).toContain('Try clearing it again.')
      expect(localStorage.getItem('mandi-pulse.install-dismissed')).toBe('1')
      expect(document.activeElement).toBe(trigger)
      click(trigger)
      expect(find('dialog[open]')).toBeTruthy()
    } finally {
      Reflect.deleteProperty(window, 'caches')
    }
  })

  it.each(['#/health', '#/settings'])('links to About from %s', async (route) => {
    history.replaceState(null, '', route)
    await Promise.all([import('./components/Health'), import('./components/SettingsScreen')])
    await act(async () => root.render(<App />))
    expect(find('a[href="#/about"]', en.about)).toBeTruthy()
  })
})
