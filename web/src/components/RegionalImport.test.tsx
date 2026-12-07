// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { en } from '../i18n/en'
import { formatters } from '../lib/format'
import { loadSettings } from '../lib/settings'
import { Today } from './Today'
import Welcome from './Welcome'

const { loadRegionalCode } = vi.hoisted(() => {
  vi.stubEnv('MODE', 'national')
  return { loadRegionalCode: vi.fn() }
})

vi.mock('./RegionArt', async (original) => {
  loadRegionalCode('RegionArt')
  return original()
})
vi.mock('../lib/region-manifest', async (original) => {
  loadRegionalCode('region-manifest')
  return original()
})

it('keeps regional modules off phone Welcome and off Today until paint and idle', async () => {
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
  const fetchOptional = vi.fn(async () => new Response(null, { status: 404 }))
  vi.stubGlobal('fetch', fetchOptional)
  const host = document.createElement('div')
  const root = createRoot(host)
  const noop = () => {}
  const now = Date.parse('2026-11-29T13:00:00+05:30')
  function frame() {
    const callbacks = frames.splice(0)
    act(() => { callbacks.forEach((callback) => callback(1)) })
  }

  try {
    await act(async () => root.render(<Welcome language="en" stateId="mp" now={now}
      t={en} choose={noop} start={noop} />))
    frame()
    frame()
    await act(async () => vi.runOnlyPendingTimers())
    expect(idle).not.toHaveBeenCalled()
    expect(loadRegionalCode).not.toHaveBeenCalled()
    expect(fetchOptional).not.toHaveBeenCalled()

    const district = release.catalogue.districts.find(({ id }) => id === 'hoshiarpur')!
    const crop = release.catalogue.crops.find(({ id }) => id === 'radish')!
    await act(async () => root.render(<Today release={release} district={district} crop={crop}
      settings={{ ...loadSettings(), language: 'en' }} view="today" currentDate="2026-11-29" now={now}
      format={formatters('en')} t={en} saveTrip={noop} saveLot={noop} changeArea={noop} selectCrop={noop}
      changeAlert={noop} focusLot={false} />))
    expect(host.querySelector('.today .hero')).toBeTruthy()
    expect(loadRegionalCode).not.toHaveBeenCalled()
    frame()
    expect(idle).not.toHaveBeenCalled()
    frame()
    await act(async () => vi.runOnlyPendingTimers())
    expect(idle).toHaveBeenCalledOnce()
    expect(loadRegionalCode).not.toHaveBeenCalled()
    expect(fetchOptional).not.toHaveBeenCalled()

    await act(async () => idle.mock.calls[0]![0]({ didTimeout: false, timeRemaining: () => 16 }))
    await vi.waitFor(async () => {
      await act(async () => {})
      expect(loadRegionalCode.mock.calls.flat()).toEqual(['RegionArt', 'region-manifest'])
      expect(fetchOptional).toHaveBeenCalledOnce()
    })
  } finally {
    await act(async () => root.unmount())
    vi.unstubAllGlobals()
    vi.useRealTimers()
  }
})
