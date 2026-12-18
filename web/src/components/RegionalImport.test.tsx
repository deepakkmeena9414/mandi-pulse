// @vitest-environment jsdom
import { mpPlace } from '../../fixtures/regional'
import { act, Suspense, use } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { en } from '../i18n/en'
import { formatters } from '../lib/format'
import { loadSettings } from '../lib/settings'
import { Today } from './Today'
import Welcome from './Welcome'

const { loadArtCode } = vi.hoisted(() => {
  vi.stubEnv('MODE', 'national')
  return { loadArtCode: vi.fn() }
})

vi.mock('./RegionArt', async (original) => {
  loadArtCode('RegionArt')
  return original()
})
vi.mock('../lib/region-manifest', async (original) => {
  loadArtCode('region-manifest')
  return original()
})

vi.mock('./Scene', async (original) => {
  loadArtCode('Scene')
  return original()
})

const noop = () => {}

function LoadingToday({ pending, now }: { pending: Promise<typeof release>; now: number }) {
  const data = use(pending)
  const district = data.catalogue.districts.find(({ id }) => id === 'hoshiarpur')!
  const crop = data.catalogue.crops.find(({ id }) => id === 'radish')!
  return <Today release={data} district={district} crop={crop}
    settings={{ ...loadSettings(), language: 'en' }} view="today" currentDate="2026-11-29" now={now}
    format={formatters('en')} t={en} saveTrip={noop} saveLot={noop} changeArea={noop} selectCrop={noop}
    changeAlert={noop} focusLot={false} saved />
}

it('waits through loading and hidden layout before importing Today artwork', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('IntersectionObserver', undefined)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => frames.push(frame))
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  const idle = vi.fn<(activate: IdleRequestCallback) => number>(() => 1)
  vi.stubGlobal('requestIdleCallback', idle)
  vi.stubGlobal('cancelIdleCallback', vi.fn())
  const fetchOptional = vi.fn<typeof fetch>(async () => new Response(null, { status: 404 }))
  vi.stubGlobal('fetch', fetchOptional)
  const host = document.createElement('div')
  document.body.append(host)
  let comparisonVisible = true
  const rects = vi.spyOn(HTMLElement.prototype, 'getClientRects').mockImplementation(() =>
    (comparisonVisible ? [{ width: 320, height: 200 }] : []) as unknown as DOMRectList)
  const root = createRoot(host)
  const now = Date.parse('2026-11-29T13:00:00+05:30')
  function frame() {
    const callbacks = frames.splice(0)
    act(() => { callbacks.forEach((callback) => callback(1)) })
  }

  try {
    vi.stubGlobal('caches', { keys: async () => [], match: vi.fn() })
    await act(async () => root.render(<Welcome language="en" stateId="mp" now={now}
      t={en} choose={noop} start={noop} />))
    frame()
    frame()
    await act(async () => vi.runOnlyPendingTimers())
    expect(idle).not.toHaveBeenCalled()
    expect(loadArtCode).not.toHaveBeenCalled()
    expect(fetchOptional).not.toHaveBeenCalled()
    expect(host.querySelector('.welcome-place')?.textContent).toBe(mpPlace.en)

    comparisonVisible = false
    let finish!: (value: typeof release) => void
    const pending = new Promise<typeof release>((resolve) => { finish = resolve })
    await act(async () => root.render(<Suspense fallback={<p role="status">Loading comparison</p>}><LoadingToday pending={pending} now={now} /></Suspense>))
    expect(host.querySelector('[role="status"]')?.textContent).toBe('Loading comparison')
    frame()
    frame()
    await act(async () => vi.runOnlyPendingTimers())
    expect(host.querySelector('.today .hero')).toBeNull()
    expect(loadArtCode).not.toHaveBeenCalled()

    await act(async () => finish(release))
    expect(host.querySelector('.today .hero')).toBeTruthy()
    frame()
    frame()
    await act(async () => vi.runOnlyPendingTimers())
    expect(idle).not.toHaveBeenCalled()
    expect(loadArtCode).not.toHaveBeenCalled()
    expect(fetchOptional).not.toHaveBeenCalled()

    comparisonVisible = true
    frame()
    frame()
    await act(async () => vi.runOnlyPendingTimers())
    expect(loadArtCode).not.toHaveBeenCalled()
    expect(fetchOptional).not.toHaveBeenCalled()

    frame()
    frame()
    await act(async () => vi.runOnlyPendingTimers())
    expect(idle).toHaveBeenCalledTimes(2)
    expect(loadArtCode).not.toHaveBeenCalled()
    await act(async () => {
      for (const [activate] of idle.mock.calls) activate({ didTimeout: false, timeRemaining: () => 16 })
    })
    await vi.waitFor(async () => {
      await act(async () => {})
      expect(loadArtCode.mock.calls.flat().sort()).toEqual(['RegionArt', 'Scene', 'region-manifest'])
      expect(fetchOptional.mock.calls.flat().filter((arg) => typeof arg === 'string')).toEqual(expect.arrayContaining([
        expect.stringContaining('mandi-yard.svg'), expect.stringContaining('regions/manifest.json'),
      ]))
    })
  } finally {
    await act(async () => root.unmount())
    host.remove()
    rects.mockRestore()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  }
})
