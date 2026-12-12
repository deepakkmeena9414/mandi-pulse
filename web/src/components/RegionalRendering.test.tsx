// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { URL as FileURL } from 'node:url'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { en } from '../i18n/en'
import { hiWelcome } from '../i18n/hi-welcome'
import { formatters } from '../lib/format'
import { About } from './About'
import RegionArt from './RegionArt'
import Welcome from './Welcome'

const entries = JSON.parse(readFileSync(new FileURL('../../public/regions/manifest.json', import.meta.url), 'utf8'))
const artOnly = { art: 'regions/art/art-only-0123456789.svg', place: entries.mp.place }
const manifest = { ...entries, 'art-only': artOnly }
const base = import.meta.env.BASE_URL

let host: HTMLDivElement
let root: ReturnType<typeof createRoot>

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(manifest))))
  host = document.createElement('div')
  document.body.append(host)
  root = createRoot(host)
})

afterEach(async () => {
  await act(async () => root.unmount())
  host.remove()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

it('reserves and labels the cold Welcome band without requesting regional assets', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('IntersectionObserver', undefined)
  const matchCached = vi.fn(async () => undefined)
  vi.stubGlobal('caches', { match: matchCached })
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => frames.push(frame))
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  vi.spyOn(HTMLElement.prototype, 'getClientRects').mockReturnValue({
    length: 1, item: () => null, [Symbol.iterator]: function* () {},
  } as DOMRectList)

  await act(async () => root.render(<Welcome language="hi" stateId="mp" now={Date.now()}
    t={hiWelcome} choose={() => {}} start={() => {}} />))
  const band = host.querySelector('.place-band')!
  const heading = band.querySelector('.place-heading')!
  const slot = band.querySelector('.place-slot')!
  const sample = host.querySelector('.welcome-sample')!
  expect(sample.textContent).toContain('₹91,592')
  expect(heading.querySelector('h1')).not.toBeNull()
  expect(heading.nextElementSibling).toBe(slot)
  expect(host.querySelector('.welcome-place')?.textContent).toBe('वेधशाला, उज्जैन')
  expect(band.querySelector('img')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()

  act(() => frames.shift()!(1))
  act(() => frames.shift()!(2))
  expect(fetch).not.toHaveBeenCalled()
  await act(async () => vi.runOnlyPendingTimers())
  expect(fetch).not.toHaveBeenCalled()

  expect(matchCached).toHaveBeenCalledOnce()
  expect(matchCached).toHaveBeenCalledWith(base + 'regions/manifest.json')
  expect(frames).toHaveLength(0)
  expect(host.querySelector('.place-band')).toBe(band)
  expect(band.querySelector('.place-slot')).toBe(slot)
  expect(host.querySelector('.welcome-sample')).toBe(sample)
  expect(band.querySelector('img')).toBeNull()
})

it.each([true, false])('loads only artwork in the active Welcome cache (photo present: %s)', async (hasPhoto) => {
  const current = 'mandi-pulse-shell-1234567890abcdef'
  const old = 'mandi-pulse-shell-0000000000000000'
  const jpg = () => new Response(new Uint8Array([255, 216, 255, 217]), { headers: { 'Content-Type': 'image/jpeg' } })
  const match = vi.fn(async (url: string, options?: CacheQueryOptions & { cacheName: string }) => {
    const cacheName = options?.cacheName
    if (url === base + '__shell/install') return Response.json({ activation: cacheName === current ? 2 : 1 })
    if (url === base + 'regions/manifest.json') return Response.json(manifest)
    if (url === base + entries.mp.photoSmall.path && (hasPhoto || cacheName === old)) return jpg()
    if (url === base + entries.mp.art) {
      return new Response('<svg/>', { headers: { 'Content-Type': 'image/svg+xml' } })
    }
    return undefined
  })
  vi.stubGlobal('caches', { keys: async () => [old, current], match })
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  await act(async () => root.render(<RegionArt stateId="mp" language="hi" cachedPlace="वेधशाला, उज्जैन" />))

  expect(fetch).not.toHaveBeenCalled()
  expect(match).toHaveBeenCalledWith(base + entries.mp.photoSmall.path, { cacheName: current })
  expect(match).not.toHaveBeenCalledWith(base + entries.mp.photoSmall.path, { cacheName: old })
  expect(host.querySelector('.place-line')?.getAttribute('src')).toMatch(/^data:image\/svg\+xml;base64,/)
  const photo = host.querySelector('picture img')
  if (hasPhoto) {
    expect(photo?.getAttribute('src')).toMatch(/^data:image\/jpeg;base64,/)
    expect(host.querySelector('picture source')).toBeNull()
    await act(async () => photo?.dispatchEvent(new Event('load')))
    expect(host.querySelector('.place-credit-wide')?.textContent).toContain('वेधशाला, उज्जैन')
  } else {
    expect(photo).toBeNull()
    expect(host.querySelector('.welcome-place')?.textContent).toBe('वेधशाला, उज्जैन')
  }
})

it('places the heading on the page and reserves a compact photo slot only at phone widths', () => {
  const shellStyles = readFileSync(new FileURL('../vivid.css', import.meta.url), 'utf8')
  const phoneStyles = shellStyles.split('@media (max-width: 767.98px)')[1]?.split('@media')[0]
  expect(phoneStyles).toMatch(/\.place-heading\s*\{[^}]*padding: 0;[^}]*background: none/)
  expect(phoneStyles).toMatch(/\.place-slot\s*\{[^}]*position: relative;[^}]*block-size: clamp\(168px, 45vw, 192px\)/)
  expect(phoneStyles).toMatch(/\.today-header \.context-chips\s*\{[^}]*margin-block-start: 8px/)

  const artStyles = readFileSync(new FileURL('./RegionArt.css', import.meta.url), 'utf8')
  expect(artStyles).toMatch(/\.place-credit-phone\s*\{ display: none; \}/)
  expect(artStyles.split('@media (max-width: 767.98px)')[1]?.split('@media')[0])
    .toMatch(/\.place-credit-phone summary\s*\{[^}]*min-inline-size: 48px;[^}]*min-block-size: 48px/)
})

it('limits the default image to the compact candidate and offers a responsive large candidate on wider fine-pointer devices', async () => {
  await act(async () => root.render(<RegionArt stateId="ka" language="en" />))
  const photo = host.querySelector<HTMLImageElement>('picture img')!
  const source = host.querySelector<HTMLSourceElement>('picture source')!
  const selected = entries.ka
  expect(photo.getAttribute('src')).toBe(base + selected.photoSmall.path)
  expect(photo.srcset).toBe(base + selected.photoSmall.path + ' 640w')
  expect(photo.sizes).toBe('100vw')
  expect(photo.width).toBe(640)
  expect(photo.height).toBe(selected.photoSmall.height)
  expect(source.media).toBe('(min-width: 768px) and (pointer: fine)')
  expect(source.srcset).toBe(`${base + selected.photoSmall.path} 640w, ${base + selected.photo} 1280w`)
  expect(source.sizes).toContain('896px')
  expect(host.querySelector('.place-line')?.getAttribute('src')).toBe(base + selected.art)
})

it.each([
  { saveData: true, effectiveType: '4g' },
  { saveData: false, effectiveType: 'slow-2g' },
  { saveData: false, effectiveType: '2g' },
])('uses line art for a constrained connection %j', async (settings) => {
  const network = Object.assign(new EventTarget(), settings)
  vi.stubGlobal('navigator', { connection: network })
  await act(async () => root.render(<RegionArt stateId="mp" language="en" />))
  expect(host.querySelector('picture')).toBeNull()
  expect(host.querySelector('.place-line')?.getAttribute('src')).toBe(base + entries.mp.art)

  await act(async () => {
    Object.assign(network, { saveData: false, effectiveType: '3g' })
    network.dispatchEvent(new Event('change'))
  })
  expect(host.querySelector('picture')).not.toBeNull()
})

it('uses the regional drawing when the photo is missing or fails', async () => {
  await act(async () => root.render(<RegionArt stateId="art-only" language="en" />))
  expect(host.querySelector('picture')).toBeNull()
  expect(host.querySelector('.place-line')?.getAttribute('src')).toBe(base + artOnly.art)

  await act(async () => root.render(<RegionArt stateId="mp" language="en" />))
  const line = host.querySelector('.place-line')!
  await act(async () => line.dispatchEvent(new Event('load')))
  await act(async () => host.querySelector('picture img')?.dispatchEvent(new Event('error')))
  expect(host.querySelector('picture, figcaption')).toBeNull()
  expect(host.querySelector('.place-line')).toBe(line)
  expect(line.getAttribute('data-loaded')).toBe('true')
})

it('waits for decode, then displays the local credit and keyboard-accessible links in Hindi and English', async () => {
  await act(async () => root.render(<RegionArt stateId="mp" language="hi" />))
  const photo = host.querySelector('picture img')!
  let resolve!: () => void
  const promise = new Promise<void>((done) => { resolve = done })
  Object.defineProperty(photo, 'decode', { value: () => promise })
  await act(async () => photo.dispatchEvent(new Event('load')))
  expect(host.querySelector('.place-viewport')?.getAttribute('data-photo')).toBe('false')
  expect(host.querySelector('figcaption')).toBeNull()

  await act(async () => resolve())
  expect(host.querySelector('.place-viewport')?.getAttribute('data-photo')).toBe('true')
  const caption = host.querySelector('.place-credit-wide')!
  expect(caption.querySelector('strong')?.textContent).toBe('वेधशाला, उज्जैन')
  expect(caption.textContent).toContain('फ़ोटो: Bernard Gagnon · CC BY-SA 3.0 · आकार बदला गया')
  const links = caption.querySelectorAll('a')
  const credit = links.item(0)
  const licence = links.item(1)
  expect(credit.href).toBe(entries.mp.source)
  expect(licence.href).toBe(entries.mp.licence.url)
  for (const link of [credit, licence]) {
    expect(link.tabIndex).toBe(0)
    link.focus()
    expect(document.activeElement).toBe(link)
  }

  await act(async () => root.render(<RegionArt stateId="mp" language="en" />))
  expect(caption.querySelector('strong')?.textContent).toBe('Vedh Shala, Ujjain')
  expect(caption.textContent).toContain('Photo: Bernard Gagnon · CC BY-SA 3.0 · resized')
})

it.each([
  ['hi', 'वेधशाला, उज्जैन', 'फ़ोटो का श्रेय', 'फ़ोटो: Bernard Gagnon', 'आकार बदला गया'],
  ['en', 'Vedh Shala, Ujjain', 'Photo credit', 'Photo: Bernard Gagnon', 'resized'],
] as const)('offers a collapsed and keyboard-reachable photo credit in %s', async (language, place, label, author, resized) => {
  await act(async () => root.render(<RegionArt stateId="mp" language={language} />))
  await act(async () => host.querySelector('picture img')?.dispatchEvent(new Event('load')))
  const disclosure = host.querySelector<HTMLDetailsElement>('.place-credit-phone')!
  const summary = disclosure.querySelector('summary')!
  expect(disclosure.open).toBe(false)
  expect(summary.textContent).toBe(place + '©')
  expect(summary.getAttribute('aria-label')).toBe(`${place} · ${label}`)
  expect(summary.tabIndex).toBe(0)
  summary.focus()
  expect(document.activeElement).toBe(summary)

  // Native summary activation, shared by clicks and the keyboard.
  await act(async () => summary.click())
  expect(disclosure.open).toBe(true)
  const panel = disclosure.querySelector('.place-credit-panel')!
  expect(panel.textContent).toContain(`${author} · CC BY-SA 3.0 · ${resized}`)
  const links = [...panel.querySelectorAll('a')]
  expect(links.map((link) => link.href)).toEqual([entries.mp.source, entries.mp.licence.url])
  for (const link of links) {
    expect(link.tabIndex).toBe(0)
    link.focus()
    expect(document.activeElement).toBe(link)
  }
  summary.focus()
  await act(async () => summary.click())
  expect(disclosure.open).toBe(false)
  expect(document.activeElement).toBe(summary)
})

it('treats a failed decode like a failed request', async () => {
  await act(async () => root.render(<RegionArt stateId="mp" language="en" />))
  const photo = host.querySelector('picture img')!
  Object.defineProperty(photo, 'decode', { value: () => Promise.reject(new Error('bad image')) })
  await act(async () => photo.dispatchEvent(new Event('load')))
  expect(host.querySelector('picture, figcaption')).toBeNull()
  expect(host.querySelector('.place-line')).not.toBeNull()
})

it('credits both sizes for all 36 photographs on About without loading any of them', async () => {
  await act(async () => {
    root.render(<About language="en" offline={false} format={formatters('en')} t={en}
      manifest={{ releaseId: 'fixture', arrivalDate: '2026-12-07', fetchedAt: '2026-12-07T08:00:00Z' }} />)
    await import('./ImageCredits')
  })
  const credits = host.querySelector('.image-credits')!
  expect(credits.querySelector('h2')?.textContent).toBe('Image credits')
  expect(credits.querySelectorAll('li')).toHaveLength(36)
  expect(credits.querySelectorAll('li a')).toHaveLength(72)
  expect(credits.textContent).toContain('Vedh Shala, Ujjain 01.jpg')
  expect(credits.textContent).toContain('1,280 / 640 px wide')
  expect(credits.querySelector('img')).toBeNull()
})
