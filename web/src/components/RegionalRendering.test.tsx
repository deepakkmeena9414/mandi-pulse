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

it('reserves the Welcome band and waits for the sample and the after-paint slot before requesting regional assets', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('IntersectionObserver', undefined)
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => frames.push(frame))
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  vi.spyOn(HTMLElement.prototype, 'getClientRects').mockReturnValue({
    length: 1, item: () => null, [Symbol.iterator]: function* () {},
  } as DOMRectList)

  await act(async () => root.render(<Welcome language="hi" stateId="mp" now={Date.now()}
    t={hiWelcome} choose={() => {}} start={() => {}} />))
  const band = host.querySelector('.place-band')!
  const sample = host.querySelector('.welcome-sample')!
  expect(sample.textContent).toContain('₹91,592')
  expect(band.querySelector('img')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()

  act(() => frames.shift()!(1))
  act(() => frames.shift()!(2))
  expect(fetch).not.toHaveBeenCalled()
  await act(async () => vi.runOnlyPendingTimers())
  expect(fetch).not.toHaveBeenCalled()

  act(() => frames.shift()!(3))
  act(() => frames.shift()!(4))
  expect(fetch).not.toHaveBeenCalled()
  await act(async () => {
    await vi.runAllTimersAsync()
    await import('./RegionArt')
    await import('./PlaceBand')
  })
  expect(fetch).toHaveBeenCalledOnce()
  expect(fetch).toHaveBeenCalledWith(base + 'regions/manifest.json', expect.anything())
  expect(host.querySelector('.place-band')).toBe(band)
  expect(host.querySelector('.welcome-sample')).toBe(sample)
  expect(band.querySelector('.place-line')?.getAttribute('src')).toBe(base + entries.mp.art)
  expect(band.querySelector('picture img')?.getAttribute('src')).toBe(base + entries.mp.photoSmall.path)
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
  const caption = host.querySelector('figcaption')!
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
