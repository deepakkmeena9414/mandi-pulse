// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { URL as FileURL } from 'node:url'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import { en } from '../i18n/en'
import { hiWelcome } from '../i18n/hi-welcome'
import { formatters } from '../lib/format'
import { About } from './About'
import { AfterPaint } from './AfterPaint'
import RegionArt from './RegionArt'
import Welcome from './Welcome'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

it('opens regional art after paint and requests welcome photography only at the desktop breakpoint', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('IntersectionObserver', undefined)
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => frames.push(frame))
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  let desktop = false
  let onChange: (() => void) | undefined
  const matchMedia = vi.fn(() => ({
    get matches() { return desktop },
    addEventListener(_: string, callback: () => void) { onChange = callback },
    removeEventListener() { onChange = undefined },
  }))
  vi.stubGlobal('matchMedia', matchMedia)
  const manifest = readFileSync(new FileURL('../../public/regions/manifest.json', import.meta.url), 'utf8')
  const entries = JSON.parse(manifest)
  const fetchManifest = vi.fn(async (url: string) => {
    expect(url).toBe(import.meta.env.BASE_URL + 'regions/manifest.json')
    return new Response(manifest)
  })
  vi.stubGlobal('fetch', fetchManifest)
  const host = document.createElement('div')
  const sheet = document.createElement('style')
  sheet.textContent = readFileSync(new FileURL('./Welcome.css', import.meta.url), 'utf8')
    + readFileSync(new FileURL('../vivid.css', import.meta.url), 'utf8')
  document.head.append(sheet)
  document.body.append(host)
  const root = createRoot(host)
  try {
    await act(async () => root.render(<Welcome language="hi" stateId="mp" now={Date.now()}
      t={hiWelcome} choose={() => {}} start={() => {}} />))
    expect(host.querySelector('.welcome-sample')?.textContent).toContain('₹91,592')
    expect(fetchManifest).not.toHaveBeenCalled()
    act(() => frames.shift()!(1))
    act(() => frames.shift()!(2))
    expect(fetchManifest).not.toHaveBeenCalled()
    await act(async () => vi.runOnlyPendingTimers())
    expect(matchMedia).toHaveBeenCalledWith('(min-width: 1024px)')
    expect(fetchManifest).not.toHaveBeenCalled()
    expect(host.querySelector('.welcome-scene img')).toBeNull()

    await act(async () => {
      desktop = true
      onChange?.()
      vi.runOnlyPendingTimers()
      await import('./RegionArt')
    })
    expect(fetchManifest).toHaveBeenCalledOnce()
    const photo = host.querySelector<HTMLImageElement>('.regional-photo img')!
    expect(photo.getAttribute('src')).toBe(import.meta.env.BASE_URL + entries.mp.photo)
    expect(photo.width).toBe(1280)
    expect(photo.height).toBe(857)
    expect(photo.getAttribute('loading')).toBe('lazy')
    expect(photo.getAttribute('decoding')).toBe('async')
    expect(host.querySelector('.regional-photo figcaption')).toBeNull()
    await act(async () => photo.dispatchEvent(new Event('load')))
    const caption = host.querySelector('.regional-photo figcaption')!
    const frame = photo.parentElement!
    expect(getComputedStyle(frame).overflow).toBe('hidden')
    expect(getComputedStyle(photo).objectFit).toBe('cover')
    expect(frame.nextElementSibling).toBe(caption)
    for (let ancestor = frame.parentElement; ancestor; ancestor = ancestor.parentElement) {
      expect(getComputedStyle(ancestor).overflow).not.toMatch(/hidden|clip/)
    }
    expect(caption.querySelector('.photo-place')?.textContent).toBe('वेधशाला, उज्जैन')
    expect(caption.textContent).not.toContain(entries.mp.title)
    expect(caption.textContent).toContain('फ़ोटो: Bernard Gagnon · CC BY-SA 3.0 · आकार बदला गया')
    expect(caption.querySelectorAll('a')[0]?.href).toContain('commons.wikimedia.org/wiki/File:')
    expect(caption.querySelectorAll('a')[1]?.href).toBe('https://creativecommons.org/licenses/by-sa/3.0/')
    for (const link of caption.querySelectorAll('a')) {
      expect(link.tabIndex).toBe(0)
      link.focus()
      expect(document.activeElement).toBe(link)
    }
    await act(async () => root.render(<Welcome language="en" stateId="mp" now={Date.now()}
      t={en} choose={() => {}} start={() => {}} />))
    expect(host.querySelector('.photo-place')?.textContent).toBe('Vedh Shala, Ujjain')
    expect(host.querySelector('.regional-photo figcaption')?.textContent).toContain('Photo: Bernard Gagnon · CC BY-SA 3.0 · resized')
    await act(async () => photo.dispatchEvent(new Event('error')))
    expect(host.querySelector('.regional-photo')).toBeNull()
    expect(host.querySelector('.welcome-scene img')?.getAttribute('src')).toBe(import.meta.env.BASE_URL + entries.mp.art)

    await act(async () => root.render(<AfterPaint className="regional-slot"><RegionArt stateId="ka" language="en" /></AfterPaint>))
    const slot = host.querySelector('.regional-slot')!
    expect(slot.querySelector('img')).toBeNull()
    const css = readFileSync(new FileURL('../vivid.css', import.meta.url), 'utf8')
    expect(css).toMatch(/\.regional-slot\s*\{[^}]*aspect-ratio:\s*20\s*\/\s*9/)
    expect(css).toMatch(/\.regional-slot::before\s*\{[^}]*var\(--furrow-mask\)/)
    expect(css).toMatch(/prefers-reduced-motion: reduce[\s\S]*transition:\s*none !important/)
    act(() => frames.shift()!(3))
    act(() => frames.shift()!(4))
    await act(async () => vi.runOnlyPendingTimers())
    const line = host.querySelector('.regional-slot img')!
    expect(line.getAttribute('src')).toBe(import.meta.env.BASE_URL + entries.ka.art)
    expect(line.getAttribute('alt')).toBe('')
    expect(line.getAttribute('aria-hidden')).toBe('true')
    expect(line.getAttribute('data-loaded')).toBe('false')
    await act(async () => line.dispatchEvent(new Event('load')))
    expect(line.getAttribute('data-loaded')).toBe('true')
    expect(host.querySelector('.regional-slot')).toBe(slot)
    expect(host.querySelector('img[src$=".jpg"]')).toBeNull()

    await act(async () => root.render(<About language="en" offline={false} format={formatters('en')} t={en}
      manifest={{ releaseId: 'fixture', arrivalDate: '2026-12-07', fetchedAt: '2026-12-07T08:00:00Z' }} />))
    const credits = host.querySelector('.image-credits')!
    expect(credits.querySelector('h2')?.textContent).toBe('Image credits')
    expect(credits.querySelectorAll('li')).toHaveLength(36)
    expect(credits.querySelectorAll('li a')).toHaveLength(72)
    expect(credits.textContent).toContain('Vedh Shala, Ujjain 01.jpg')
    expect(credits.textContent).toContain('Photos were resized')
    expect(credits.querySelector('img')).toBeNull()
  } finally {
    await act(async () => root.unmount())
    sheet.remove()
    host.remove()
  }
})
