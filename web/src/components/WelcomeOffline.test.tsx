// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { enWelcome } from '../i18n/welcome'
import Welcome from './Welcome'

const { loadArt } = vi.hoisted(() => ({ loadArt: vi.fn() }))
vi.mock('./RegionArt', async () => {
  loadArt()
  throw new Error('Artwork chunk unavailable offline')
})

it('keeps the built-in Welcome name when the cache hits and the lazy chunk fails', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('IntersectionObserver', undefined)
  vi.stubGlobal('caches', { match: vi.fn(async () => Response.json({})) })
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
    expect(label.textContent).toBe('Vedh Shala, Ujjain')
    await flushPaint()
    expect(host.querySelector('.welcome-place')).toBe(label)
    await flushPaint()
    await vi.waitFor(async () => {
      await act(async () => {})
      expect(loadArt).toHaveBeenCalledOnce()
      expect(reported).toHaveBeenCalled()
    })
    expect(host.querySelector('.place-slot')?.childElementCount).toBe(0)
    expect(host.querySelector('.welcome-place')).toBe(label)
    expect(label.textContent).toBe('Vedh Shala, Ujjain')
  } finally {
    await act(async () => root.unmount())
    host.remove()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  }
})
