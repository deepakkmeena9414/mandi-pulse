// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import { AfterPaint } from './AfterPaint'
import Scene from './Scene'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

it.each(['road', 'grain', 'yard', 'crop'] as const)('waits for the comparison to paint and the %s slot to approach view', async (name) => {
  vi.useFakeTimers()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => frames.push(frame))
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  let visible: () => void = () => { throw new Error('Observer is not ready') }
  vi.stubGlobal('IntersectionObserver', class {
    constructor(callback: IntersectionObserverCallback) {
      visible = () => callback([{ isIntersecting: true } as IntersectionObserverEntry], this as unknown as IntersectionObserver)
    }
    observe() {}
    disconnect() {}
  })
  const fetchArt = vi.fn(async () => new Response('<svg xmlns="http://www.w3.org/2000/svg" />', {
    headers: { 'Content-Type': 'image/svg+xml' },
  }))
  vi.stubGlobal('fetch', fetchArt)
  const host = document.createElement('div')
  const root = createRoot(host)
  try {
    await act(async () => root.render(<><strong>₹91,592</strong><AfterPaint><Scene name={name} /></AfterPaint></>))
    expect(host.textContent).toBe('₹91,592')
    expect(fetchArt).not.toHaveBeenCalled()
    act(() => frames.shift()!(1))
    expect(fetchArt).not.toHaveBeenCalled()
    act(() => frames.shift()!(2))
    expect(fetchArt).not.toHaveBeenCalled()
    act(() => vi.runOnlyPendingTimers())
    expect(fetchArt).not.toHaveBeenCalled()
    await act(async () => visible())
    expect(fetchArt).not.toHaveBeenCalled()
    await act(async () => vi.runOnlyPendingTimersAsync())
    expect(fetchArt).toHaveBeenCalledOnce()
    expect(host.querySelector('.scene-svg svg')).toBeTruthy()
  } finally {
    await act(async () => root.unmount())
  }
})
