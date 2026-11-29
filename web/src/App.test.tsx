// @vitest-environment jsdom
import { act, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import type { Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { release } from '../fixtures/nov-29'
import { App } from './App'
import { en } from './i18n/en'
import { hi } from './i18n/hi'
import { loadFixture } from './lib/market-data'
import { loadSettings, saveSettings } from './lib/settings'
import type { Settings } from './lib/settings'

vi.mock('./lib/market-data', async (importOriginal) => ({
  ...await importOriginal<typeof import('./lib/market-data')>(),
  loadFixture: vi.fn(),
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

function completeGps(longitude: number, accuracy: number) {
  act(() => returnPosition({
    coords: { longitude, latitude: 31.53, accuracy, altitude: null, altitudeAccuracy: null, heading: null, speed: null },
    timestamp: Date.now(),
  } as GeolocationPosition))
}

const hoshiarpur = { districtId: 'hoshiarpur' }
const freshLot = { ...hoshiarpur, cropId: 'radish', variety: 'Raddish', grade: 'Grade A', confirmed: true }

beforeEach(() => {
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
  vi.mocked(loadFixture).mockResolvedValue(release)
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-29T12:30:00Z'))
  localStorage.clear()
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
})

describe('review regressions', () => {
  it('keeps the exact ₹1,000 Hoshiarpur radish gain within the threshold', async () => {
    await openApp({
      ...hoshiarpur, lot: freshLot,
      trip: { ...loadSettings().trip, loadQuintals: 3.6, rates: { tractor: 20 }, minimumGainPerTrip: 1000 },
    })
    expect(find('.hero h2').textContent).toBe('Kalanaur')
    expect(find('.hero .baseline').textContent).toContain('Tanda Urmur')
    expect(find('.hero').textContent).toContain(en.belowMinimum)
    expect(find('.hero').textContent).not.toContain(en.aboveMinimum)
  })

  it('preserves language and theme changes made while a valid GPS request is pending', async () => {
    await openDistrictStep()
    click(find<HTMLButtonElement>('button', en.theme))
    click(find<HTMLButtonElement>('button', `${en.language} · ${en.hindi}`))
    completeGps(75.91, 30)
    expect(loadSettings()).toMatchObject({ ...hoshiarpur, language: 'hi', theme: 'dark' })
    expect(find('h1').textContent).toContain(hi.today)
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('keeps the district picker open when a 5 km GPS fix crosses Hoshiarpur’s western boundary', async () => {
    await openDistrictStep()
    completeGps(75.701, 5000)
    expect(loadSettings().districtId).toBeNull()
    expect(find('h1').textContent).toBe(en.chooseDistrict)
    expect(find('[role="status"]', en.locationFallback)).toBeTruthy()
    expect(document.activeElement).toBe(find('input[type="search"]'))
    click(find<HTMLButtonElement>('button', 'Hoshiarpur'))
    expect(loadSettings().districtId).toBe('hoshiarpur')
  })

  it('labels the effective 12 km Kalanaur override as farmer-entered in the breakdown and editor', async () => {
    await openApp(hoshiarpur)
    click(find<HTMLButtonElement>('button', en.edit))
    click(find<HTMLElement>('summary', en.perMandi))
    changeInput('km-pb-kalanaur', '12')

    const fieldset = find('legend', 'Kalanaur').closest('fieldset')!
    expect(fieldset.textContent).toContain('Default · 30')
    const editorOrigin = fieldset.querySelector('p.meta')?.textContent
    click(find<HTMLButtonElement>('button', en.save))

    const kalanaur = find('h3', 'Kalanaur').closest('li')!
    const breakdown = kalanaur.querySelector('details')!
    click(breakdown.querySelector('summary')!)
    expect(kalanaur.querySelector('.market-heading')?.textContent).toContain('12 km')
    const labels = [breakdown.querySelector('.meta')?.textContent, editorOrigin]
    expect(labels).toEqual(['Farmer-entered distance', 'Farmer-entered distance'])
  })

  it('focuses the crop heading when leaving Today from the focused change-area button', async () => {
    await openApp(hoshiarpur)
    const changeArea = find<HTMLButtonElement>('button', en.changeArea)
    changeArea.focus()
    expect(document.activeElement).toBe(changeArea)
    click(changeArea)
    expect(find('h1').textContent).toBe(en.chooseCrop)
    expect(document.activeElement).toBe(find('h1'))
  })

  it('identifies the collapsed 101% Kalanaur fee and reopens its section with focus on the field', async () => {
    await openApp(hoshiarpur)
    click(find<HTMLButtonElement>('button', en.edit))
    const summary = find<HTMLElement>('summary', en.perMandi)
    click(summary)
    changeInput('fee-pb-kalanaur', '101')
    const fee = find<HTMLInputElement>('#fee-pb-kalanaur')
    expect(fee.getAttribute('aria-invalid')).toBe('true')
    click(summary)

    const details = summary.closest('details')!
    expect(details.open).toBe(false)
    expect(find<HTMLButtonElement>('button', en.save).disabled).toBe(true)
    const fixFee = find<HTMLButtonElement>('.editor-footer button', `Kalanaur · ${en.feePct}`)
    click(fixFee)
    expect(details.open).toBe(true)
    expect(document.activeElement).toBe(fee)
    changeInput('fee-pb-kalanaur', '10')
    expect(find<HTMLButtonElement>('button', en.save).disabled).toBe(false)
  })

  it.each([
    ['en', en],
    ['hi', hi],
  ] as const)('uses a plain offline notice when the fixture chunk fails to load (%s)', async (language, t) => {
    vi.mocked(loadFixture).mockRejectedValue(new Error('Offline chunk unavailable'))
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    await openApp({ ...hoshiarpur, language })
    expect(find('[role="alert"] h1').textContent).toBe(t.error)
    expect(find('[role="alert"] p').textContent).toBe(t.errorOfflineBody)
    expect(find<HTMLButtonElement>('[role="alert"] button', t.retry)).toBeTruthy()
    expect(find('.banners .notice').textContent).toBe(language === 'en' ? 'Offline' : 'ऑफ़लाइन')
  })
})
