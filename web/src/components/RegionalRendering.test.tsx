// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { URL as FileURL } from 'node:url'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mpPlace, photoFixture, published } from '../../fixtures/regional'
import { cachedManifest } from '../lib/cached-region'
import { en } from '../i18n/en'
import { hiWelcome } from '../i18n/hi-welcome'
import { formatters } from '../lib/format'
import { About } from './About'
import RegionArt from './RegionArt'
import Welcome from './Welcome'

const photoAsset = {
  ...photoFixture,
  art: 'regions/art/fixture-0123456789.svg',
  photo: 'regions/photo/fixture-abcdef0123.jpg',
  photoSmall: { ...photoFixture.photoSmall, path: 'regions/photo/fixture-1234567890.jpg' },
}
const artOnly = { art: 'regions/art/art-only-0123456789.svg', place: photoAsset.place }
const manifest = { ...published, fixture: photoAsset, 'art-only': artOnly }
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
  vi.stubGlobal('caches', { keys: async () => [], match: matchCached })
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
  expect(host.querySelector('.welcome-place')?.textContent).toBe(mpPlace.hi)
  expect(band.querySelector('img')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()

  act(() => frames.shift()!(1))
  act(() => frames.shift()!(2))
  expect(fetch).not.toHaveBeenCalled()
  await act(async () => vi.runOnlyPendingTimers())
  expect(fetch).not.toHaveBeenCalled()

  expect(matchCached).not.toHaveBeenCalled()
  expect(frames).toHaveLength(0)
  expect(host.querySelector('.place-band')).toBe(band)
  expect(band.querySelector('.place-slot')).toBe(slot)
  expect(host.querySelector('.welcome-sample')).toBe(sample)
  expect(band.querySelector('img')).toBeNull()
})

it('drops Welcome artwork on activation and checks the active generation again when 2G ends', async () => {
  vi.useFakeTimers()
  const worker = new EventTarget()
  const connection = Object.assign(new EventTarget(), { effectiveType: '2g' })
  vi.stubGlobal('navigator', { serviceWorker: worker, connection })
  vi.stubGlobal('IntersectionObserver', undefined)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  vi.spyOn(HTMLElement.prototype, 'getClientRects').mockReturnValue([{ width: 320 }] as unknown as DOMRectList)
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => frames.push(frame))
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  const previous = 'mandi-pulse-shell-0000000000000000'
  const current = 'mandi-pulse-shell-1234567890abcdef'
  let active = previous
  const match = vi.fn(async (url: string, { cacheName }: MultiCacheQueryOptions) => {
    if (url.endsWith('__shell/install')) return Response.json({ activation: cacheName === active ? 2 : 1 })
    if (url.endsWith('regions/manifest.json')) {
      return Response.json(cacheName === previous ? manifest : { fixture: { art: photoAsset.art, place: photoAsset.place } })
    }
    if (url === base + photoAsset.art && cacheName === previous) {
      return new Response('<svg/>', { headers: { 'Content-Type': 'image/svg+xml' } })
    }
    if (url === base + photoAsset.photoSmall.path) return new Response('old', { headers: { 'Content-Type': 'image/jpeg' } })
    return undefined
  })
  vi.stubGlobal('caches', { keys: async () => [previous, current], match })
  await act(async () => root.render(<Welcome language="hi" stateId="fixture" now={Date.now()}
    t={hiWelcome} choose={() => {}} start={() => {}} />))
  for (let paint = 0; paint < 2; paint++) {
    act(() => frames.shift()!(1))
    act(() => frames.shift()!(2))
    await act(async () => vi.runAllTimersAsync())
  }
  await act(async () => { await vi.dynamicImportSettled() })
  expect(host.querySelector('.place-line')).not.toBeNull()
  expect(host.querySelector('picture')).toBeNull()

  active = current
  match.mockClear()
  await act(async () => worker.dispatchEvent(new Event('controllerchange')))
  expect(host.querySelector('.place-line')).toBeNull()
  expect(match).toHaveBeenCalledWith(base + 'regions/manifest.json', { cacheName: current })
  match.mockClear()
  connection.effectiveType = '4g'
  await act(async () => connection.dispatchEvent(new Event('change')))
  expect(match).toHaveBeenCalledWith(base + 'regions/manifest.json', { cacheName: current })
  expect(match).not.toHaveBeenCalledWith(base + 'regions/manifest.json', { cacheName: previous })
  expect(match).not.toHaveBeenCalledWith(base + photoAsset.photoSmall.path, expect.anything())
  expect(host.querySelector('picture')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})

it('clears the old JPEG and waits for activation before reading the new Welcome cache', async () => {
  const worker = new EventTarget()
  const controller = Object.assign(new EventTarget(), { state: 'activating' })
  vi.stubGlobal('navigator', { serviceWorker: worker })
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  const previous = 'mandi-pulse-shell-0000000000000000'
  const current = 'mandi-pulse-shell-1234567890abcdef'
  const currentMarker: { activation?: number } = {}
  const match = vi.fn(async (url: string, { cacheName }: MultiCacheQueryOptions) => {
    if (url.endsWith('__shell/install')) return Response.json(cacheName === previous ? { activation: 1 } : currentMarker)
    if (url.endsWith('regions/manifest.json')) {
      return Response.json(cacheName === previous ? manifest : { fixture: { art: photoAsset.art, place: photoAsset.place } })
    }
    if (url === base + photoAsset.photoSmall.path) return new Response('old', { headers: { 'Content-Type': 'image/jpeg' } })
    if (url === base + photoAsset.art) return new Response('<svg/>', { headers: { 'Content-Type': 'image/svg+xml' } })
    return undefined
  })
  vi.stubGlobal('caches', { keys: async () => [previous, current], match })
  await act(async () => root.render(<RegionArt stateId="fixture" language="en" cacheOnly={cachedManifest} />))
  expect(host.querySelector('picture img')).not.toBeNull()

  match.mockClear()
  Object.assign(worker, { controller })
  await act(async () => worker.dispatchEvent(new Event('controllerchange')))
  expect(host.querySelector('figure')).toBeNull()
  expect(match).not.toHaveBeenCalled()
  currentMarker.activation = 2
  controller.state = 'activated'
  await act(async () => controller.dispatchEvent(new Event('statechange')))
  expect(match).toHaveBeenCalledWith(base + 'regions/manifest.json', { cacheName: current })
  expect(host.querySelector('.place-line')).not.toBeNull()
  expect(host.querySelector('picture')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})

it('discards a pending JPEG if another tab activates a worker before it arrives', async () => {
  const worker = new EventTarget()
  vi.stubGlobal('navigator', { serviceWorker: worker })
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  let finish!: (image: Response) => void
  const pending = new Promise<Response>((resolve) => { finish = resolve })
  const match = vi.fn(async (url: string) => url === base + photoAsset.photoSmall.path ? pending : undefined)
  vi.stubGlobal('caches', { match })
  const lookup = vi.fn<typeof cachedManifest>().mockResolvedValue(undefined)
    .mockResolvedValueOnce({ cacheName: 'previous', response: Response.json(manifest) })
  await act(async () => root.render(<RegionArt stateId="fixture" language="en" cacheOnly={lookup} />))
  expect(match).toHaveBeenCalledWith(base + photoAsset.photoSmall.path, { cacheName: 'previous' })
  Object.assign(worker, { controller: Object.assign(new EventTarget(), { state: 'activating' }) })
  await act(async () => worker.dispatchEvent(new Event('controllerchange')))
  expect(lookup).toHaveBeenCalledTimes(1)
  await act(async () => finish(new Response('old', { headers: { 'Content-Type': 'image/jpeg' } })))
  expect(host.querySelector('figure')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})

it.each([true, false])('loads only artwork in the active Welcome cache (photo present: %s)', async (hasPhoto) => {
  const current = 'mandi-pulse-shell-1234567890abcdef'
  const old = 'mandi-pulse-shell-0000000000000000'
  const jpg = () => new Response(new Uint8Array([255, 216, 255, 217]), { headers: { 'Content-Type': 'image/jpeg' } })
  const match = vi.fn(async (url: string, options?: CacheQueryOptions & { cacheName: string }) => {
    const cacheName = options?.cacheName
    if (url === base + '__shell/install') return Response.json({ activation: cacheName === current ? 2 : 1 })
    if (url === base + 'regions/manifest.json') return Response.json(manifest)
    if (url === base + photoAsset.photoSmall.path && (hasPhoto || cacheName === old)) return jpg()
    if (url === base + photoAsset.art) {
      return new Response('<svg/>', { headers: { 'Content-Type': 'image/svg+xml' } })
    }
    return undefined
  })
  vi.stubGlobal('caches', { keys: async () => [old, current], match })
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  await act(async () => root.render(<RegionArt stateId="fixture" language="hi" cacheOnly={cachedManifest} />))

  expect(fetch).not.toHaveBeenCalled()
  expect(match).toHaveBeenCalledWith(base + photoAsset.photoSmall.path, { cacheName: current })
  expect(match).not.toHaveBeenCalledWith(base + photoAsset.photoSmall.path, { cacheName: old })
  expect(host.querySelector('.place-line')?.getAttribute('src')).toMatch(/^data:image\/svg\+xml;base64,/)
  const photo = host.querySelector('picture img')
  if (hasPhoto) {
    expect(photo?.getAttribute('src')).toMatch(/^data:image\/jpeg;base64,/)
    expect(host.querySelector('picture source')).toBeNull()
    await act(async () => photo?.dispatchEvent(new Event('load')))
    expect(host.querySelector('.place-credit-wide')?.textContent).toContain('नमूना झील')
  } else {
    expect(photo).toBeNull()
    expect(host.querySelector('.welcome-place')?.textContent).toBe('नमूना झील')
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
  await act(async () => root.render(<RegionArt stateId="fixture" language="en" />))
  const photo = host.querySelector<HTMLImageElement>('picture img')!
  const source = host.querySelector<HTMLSourceElement>('picture source')!
  const selected = photoAsset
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

// JSDOM does not implement picture selection. Evaluate the emitted fine-pointer
// sizes and width descriptors with the default 16px initial font size.
function selectedPhoto(source: HTMLSourceElement, viewport: number, density: number) {
  for (const rule of source.sizes.split(', ')) {
    const match = /^(?:\(min-width: (\d+)px\) )?(.*)$/.exec(rule)!
    if (viewport < Number(match[1] ?? 0)) continue
    const length = match[2]!
    const slot = length === 'calc(100vw - 32px)' ? viewport - 32
      : length === 'calc(34rem - 32px)' ? 34 * 16 - 32 : Number(length.replace(/px$/, ''))
    expect(Number.isFinite(slot)).toBe(true)
    const candidates = source.srcset.split(', ').map((item) => item.split(' '))
    return (candidates.find(([, width]) => parseInt(width!) >= slot * density) ?? candidates.at(-1))?.[0]
  }
  throw new Error('No matching source size')
}

it.each([
  [800, 1, photoAsset.photoSmall.path],
  [879, 1, photoAsset.photoSmall.path],
  [800, 2, photoAsset.photo],
  [880, 1, photoAsset.photo],
  [1024, 1, photoAsset.photo],
] as const)('selects the fine-pointer JPEG at %i CSS px and %i×', async (viewport, density, path) => {
  await act(async () => root.render(<RegionArt stateId="fixture" language="en" />))
  const source = host.querySelector<HTMLSourceElement>('picture source')!
  expect(selectedPhoto(source, viewport, density)).toBe(base + path)
})

it.each([
  { saveData: true, effectiveType: '4g' },
  { saveData: false, effectiveType: 'slow-2g' },
  { saveData: false, effectiveType: '2g' },
])('uses line art for a constrained connection %j', async (settings) => {
  const network = Object.assign(new EventTarget(), settings)
  vi.stubGlobal('navigator', { connection: network })
  await act(async () => root.render(<RegionArt stateId="fixture" language="en" />))
  expect(host.querySelector('picture')).toBeNull()
  expect(host.querySelector('.place-line')?.getAttribute('src')).toBe(base + photoAsset.art)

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

  await act(async () => root.render(<RegionArt stateId="fixture" language="en" />))
  const line = host.querySelector('.place-line')!
  await act(async () => line.dispatchEvent(new Event('load')))
  await act(async () => host.querySelector('picture img')?.dispatchEvent(new Event('error')))
  expect(host.querySelector('picture, figcaption')).toBeNull()
  expect(host.querySelector('.place-line')).toBe(line)
  expect(line.getAttribute('data-loaded')).toBe('true')
})

it('waits for decode, then displays the local credit and keyboard-accessible links in Hindi and English', async () => {
  await act(async () => root.render(<RegionArt stateId="fixture" language="hi" />))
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
  expect(caption.querySelector('strong')?.textContent).toBe('नमूना झील')
  expect(caption.textContent).toContain('फ़ोटो: Fixture artist · CC BY 4.0 · आकार बदला गया')
  const links = caption.querySelectorAll('a')
  const credit = links.item(0)
  const licence = links.item(1)
  expect(credit.href).toBe(photoAsset.source)
  expect(licence.href).toBe(photoAsset.licence.url)
  for (const link of [credit, licence]) {
    expect(link.tabIndex).toBe(0)
    link.focus()
    expect(document.activeElement).toBe(link)
  }

  await act(async () => root.render(<RegionArt stateId="fixture" language="en" />))
  expect(caption.querySelector('strong')?.textContent).toBe('Fixture lake')
  expect(caption.textContent).toContain('Photo: Fixture artist · CC BY 4.0 · resized')
})

it.each([
  ['hi', 'नमूना झील', 'फ़ोटो का श्रेय', 'फ़ोटो: Fixture artist', 'आकार बदला गया'],
  ['en', 'Fixture lake', 'Photo credit', 'Photo: Fixture artist', 'resized'],
] as const)('offers a collapsed and keyboard-reachable photo credit in %s', async (language, place, label, author, resized) => {
  await act(async () => root.render(<RegionArt stateId="fixture" language={language} />))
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
  expect(panel.textContent).toContain(`${author} · CC BY 4.0 · ${resized}`)
  const links = [...panel.querySelectorAll('a')]
  expect(links.map((link) => link.href)).toEqual([photoAsset.source, photoAsset.licence.url])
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
  await act(async () => root.render(<RegionArt stateId="fixture" language="en" />))
  const photo = host.querySelector('picture img')!
  Object.defineProperty(photo, 'decode', { value: () => Promise.reject(new Error('bad image')) })
  await act(async () => photo.dispatchEvent(new Event('load')))
  expect(host.querySelector('picture, figcaption')).toBeNull()
  expect(host.querySelector('.place-line')).not.toBeNull()
})

it('credits both sizes only for photographed regions on About without loading any of them', async () => {
  await act(async () => {
    root.render(<About language="en" offline={false} format={formatters('en')} t={en}
      manifest={{ releaseId: 'fixture', arrivalDate: '2026-12-07', fetchedAt: '2026-12-07T08:00:00Z' }} />)
    await import('./ImageCredits')
  })
  const credits = host.querySelector('.image-credits')!
  expect(credits.querySelector('h2')?.textContent).toBe('Image credits')
  const titles = Object.values(manifest).flatMap((entry) => 'photo' in entry && entry.photo ? [entry.title] : [])
  expect(credits.querySelectorAll('li')).toHaveLength(titles.length)
  expect(credits.querySelectorAll('li a')).toHaveLength(2 * titles.length)
  expect([...credits.querySelectorAll('li strong')].map((node) => node.textContent)).toEqual(titles)
  expect(credits.textContent?.match(/1,280 \/ 640 px wide/g)).toHaveLength(titles.length)
  expect(credits.querySelector('img')).toBeNull()
})
