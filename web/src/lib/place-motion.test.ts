// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { observePlaceMotion } from './place-motion'

function setupMotion(reducedMotion: boolean, cssScroll = false, finePointer = true) {
  const viewport = document.createElement('div')
  const band = document.createElement('header')
  const reduced = Object.assign(new EventTarget(), { matches: reducedMotion })
  const fine = Object.assign(new EventTarget(), { matches: finePointer })
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('matchMedia', (query: string) => query.includes('reduced-motion') ? reduced : fine)
  vi.stubGlobal('CSS', { supports: () => cssScroll })
  vi.stubGlobal('scrollY', 0)
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => frames.push(frame))
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  vi.spyOn(band, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 200, 100))
  const stop = observePlaceMotion(viewport, band)!
  const move = (pointerType: 'mouse' | 'touch') => band.dispatchEvent(Object.assign(new Event('pointermove'), {
    pointerType, clientX: 200, clientY: 0,
  }))
  return { viewport, band, reduced, frames, stop, move }
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('keeps the reduced-motion path static and removes movement when the preference changes', () => {
  const { viewport, reduced, frames, stop, move } = setupMotion(true)
  try {
    window.dispatchEvent(new Event('scroll'))
    move('mouse')
    expect(frames).toHaveLength(0)
    expect(viewport.getAttribute('style')).toBeNull()

    reduced.matches = false
    reduced.dispatchEvent(new Event('change'))
    move('mouse')
    frames.shift()!(1)
    expect(viewport.style.getPropertyValue('--place-tilt-x')).toBe('2deg')

    reduced.matches = true
    reduced.dispatchEvent(new Event('change'))
    expect(viewport.style.getPropertyValue('--place-tilt-x')).toBe('')
    window.dispatchEvent(new Event('scroll'))
    move('mouse')
    expect(frames).toHaveLength(0)
  } finally { stop() }
})

it('uses one passive fallback listener, coalesces input, caps tilt and resets on leave', () => {
  const events = vi.spyOn(window, 'addEventListener')
  const { viewport, band, frames, stop, move } = setupMotion(false)
  try {
    expect(events.mock.calls.filter(([type]) => type === 'scroll')).toEqual([
      ['scroll', expect.any(Function), { passive: true }],
    ])
    vi.stubGlobal('scrollY', 180)
    window.dispatchEvent(new Event('scroll'))
    window.dispatchEvent(new Event('scroll'))
    move('touch')
    move('mouse')
    expect(frames).toHaveLength(1)
    frames.shift()!(1)
    expect(viewport.style.getPropertyValue('--place-scroll')).toBe('0.5')
    expect(viewport.style.getPropertyValue('--place-tilt-x')).toBe('2deg')
    expect(viewport.style.getPropertyValue('--place-tilt-y')).toBe('2deg')
    band.dispatchEvent(new Event('pointerleave'))
    expect(viewport.style.getPropertyValue('--place-tilt-x')).toBe('')
    move('touch')
    expect(frames).toHaveLength(0)
  } finally { stop() }
})

it('leaves scrolling to CSS when supported and skips tilt for coarse pointers', () => {
  const { viewport, frames, stop, move } = setupMotion(false, true, false)
  try {
    window.dispatchEvent(new Event('scroll'))
    move('mouse')
    expect(frames).toHaveLength(0)
    expect(viewport.getAttribute('style')).toBeNull()
  } finally { stop() }
})
