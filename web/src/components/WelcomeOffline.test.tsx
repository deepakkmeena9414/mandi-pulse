// @vitest-environment jsdom
import { mpPlace } from '../../fixtures/regional'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { enWelcome } from '../i18n/welcome'

it.each([
  { activeHit: false, scenario: 'ignores a predecessor-only manifest without loading artwork code' },
  { activeHit: true, scenario: 'keeps the built-in name when the active cache hits and the lazy chunk fails' },
])('Welcome $scenario', async ({ activeHit }) => {
  // PlaceBand's React.lazy remembers a rejected import for its entire module lifetime.
  vi.resetModules()
  const loadArt = vi.fn(() => { throw new Error('Artwork chunk unavailable offline') })
  vi.doMock('./RegionArt', loadArt)
  const { default: Welcome } = await import('./Welcome')
  vi.useFakeTimers()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('IntersectionObserver', undefined)
  const current = 'mandi-pulse-shell-0123456789abcdef'
  const previous = 'mandi-pulse-shell-ffffffffffffffff'
  const match = vi.fn(async (url: string, options?: MultiCacheQueryOptions) => {
    if (url.endsWith('__shell/install')) return Response.json({ activation: options?.cacheName === current ? 2 : 1 })
    // An unscoped match would hit the predecessor first.
    return options?.cacheName !== current || activeHit ? Response.json({}) : undefined
  })
  vi.stubGlobal('caches', { keys: async () => [previous, current], match })
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => frames.push(frame))
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  vi.spyOn(HTMLElement.prototype, 'getClientRects').mockReturnValue([{ width: 320 }] as unknown as DOMRectList)
  const reported = vi.spyOn(console, 'error').mockImplementation(() => {})
  const host = document.createElement('div')
  document.body.append(host)
  const root = createRoot(host)

  async function flushPaint() {
    act(() => frames.shift()!(1))
    act(() => frames.shift()!(2))
    await act(async () => vi.runAllTimersAsync())
  }

  try {
    await act(async () => root.render(<Welcome language="en" stateId="mp" now={Date.now()}
      t={enWelcome} choose={() => {}} start={() => {}} />))
    const label = host.querySelector('.welcome-place')!
    expect(label.textContent).toBe(mpPlace.en)
    await flushPaint()
    expect(host.querySelector('.welcome-place')).toBe(label)
    expect(match).toHaveBeenCalledWith(import.meta.env.BASE_URL + 'regions/manifest.json', { cacheName: current })
    if (!activeHit) {
      expect(frames).toHaveLength(0)
      expect(loadArt).not.toHaveBeenCalled()
      return
    }
    await flushPaint()
    await vi.waitFor(async () => {
      await act(async () => {})
      expect(loadArt).toHaveBeenCalledOnce()
      expect(reported).toHaveBeenCalled()
    })
    expect(host.querySelector('.place-slot')?.childElementCount).toBe(0)
    expect(host.querySelector('.welcome-place')).toBe(label)
    expect(label.textContent).toBe(mpPlace.en)
  } finally {
    vi.doUnmock('./RegionArt')
    await act(async () => root.unmount())
    host.remove()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  }
})
