// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { App } from '../App'
import { en } from '../i18n/en'
import { hi } from '../i18n/hi'
import type { HealthReport } from '../lib/contracts'
import { loadBundle, loadCatalogue, loadHealth, readCoverage } from '../lib/published'
import { Health } from './Health'
import { formatters } from '../lib/format'
import { todayInIst } from '../lib/market-data'

vi.mock('../lib/published', async (importOriginal) => ({
  ...await importOriginal<typeof import('../lib/published')>(),
  loadBundle: vi.fn(),
  loadHealth: vi.fn(),
  loadCatalogue: vi.fn(),
  readCoverage: vi.fn(),
}))

const manifest = release.manifest
const complete: HealthReport = {
  schemaVersion: 1, status: 'ok', attemptedAt: manifest.fetchedAt, targetDate: manifest.arrivalDate,
  sourceUpdatedAt: null, nextAttemptAt: '2026-11-30T01:45:00Z', expectedRows: 10, receivedRows: 10,
  lastComplete: { arrivalDate: manifest.arrivalDate, fetchedAt: manifest.fetchedAt, releaseId: manifest.releaseId },
  quality: { raw: 10, screened: 8, excluded: 2, reasons: { modal_below_100: 2 } },
  coverage: [{ stateId: 'pb', cropId: 'radish', matchedQuotes: 2, positiveLocalPairs: 1, groups: 1, markets: 2 }],
  missingDates: ['2026-11-28'], reason: null,
}
const retrieval = Date.parse(manifest.fetchedAt)
let host: HTMLDivElement
let root: ReturnType<typeof createRoot>

beforeEach(() => {
  vi.clearAllMocks()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  localStorage.clear()
  history.replaceState(null, '', '/')
  vi.mocked(loadCatalogue).mockResolvedValue(release.catalogue)
  vi.mocked(loadHealth).mockResolvedValue({ manifest, report: complete, retrievedAt: retrieval, saved: false })
  host = document.createElement('div')
  document.body.append(host)
  root = createRoot(host)
})

afterEach(() => {
  act(() => root.unmount())
  host.remove()
  vi.unstubAllGlobals()
})

async function open(currentDate = manifest.arrivalDate, offline = false, language: 'en' | 'hi' = 'en') {
  await act(async () => root.render(<Health currentDate={currentDate} offline={offline} language={language}
    format={formatters(language)} t={language === 'en' ? en : hi} />))
}

describe('public health', () => {
  it('opens from the shareable route before loading the comparison or onboarding', async () => {
    history.replaceState(null, '', '/#/health')
    await act(async () => root.render(<App />))
    await act(async () => { await import('./Health') })
    expect(host.querySelector('h1')?.textContent).toBe(en.health)
    expect(loadHealth).toHaveBeenCalled()
    expect(loadBundle).not.toHaveBeenCalled()
  })

  it('shows complete attempt, IST timestamp, exclusions, and named coverage for the current release', async () => {
    await open()
    expect(host.querySelector('.chip')?.textContent).toBe(en.attemptOk)
    for (const text of ['IST', en.lastGood, manifest.releaseId.slice(0, 8), en.reasonLow, 'Punjab', 'Radish']) {
      expect(host.textContent).toContain(text)
    }
  })

  it('distinguishes a retained complete capture and lists carried mandis on the active day', async () => {
    vi.mocked(loadHealth).mockResolvedValue({
      manifest, report: { ...complete, reason: 'same_day_thinner_capture', carriedForwardQuotes: 1, receivedRows: 3 },
      retrievedAt: retrieval, saved: false,
    })
    vi.mocked(readCoverage).mockResolvedValue({
      marketShard: release.markets.pb!,
      quoteShard: { ...release.quotes[0]!, quotes: [release.quotes[0]!.quotes[0]!], carriedQuotes: [{
        ...release.quotes[0]!.quotes[1]!, carriedForward: true, arrivalDate: '2026-11-28', fetchedAt: '2026-11-28T11:00:00Z',
      }] },
    })
    await open()
    expect(host.querySelector('.health-summary')?.textContent).toContain(en.retainedCapture)
    expect(host.querySelector('.health-summary')?.textContent).toContain(`${en.carriedQuotes} 1`)
    const check = [...host.querySelectorAll('button')].find((button) => button.textContent === en.checkMandis)!
    await act(async () => check.click())
    const results = host.querySelector('[aria-live]')?.textContent
    expect(results).toContain(`${en.staleMandis} 1Kalanaur`)
    expect(results).toContain(`${en.missingMandis} 4`)
    expect(results).not.toContain('Tanda Urmur')
  })

  it('recomputes the checked stale mandis after IST midnight without fetching again', async () => {
    const shard = release.quotes[0]!
    const [tanda, kalanaur] = shard.quotes
    const carry = { carriedForward: true, arrivalDate: '2026-11-28', fetchedAt: '2026-11-28T11:00:00Z' } as const
    vi.mocked(readCoverage).mockResolvedValue({
      marketShard: release.markets.pb!,
      quoteShard: { ...shard, quotes: [tanda!], carriedQuotes: [
        { ...tanda!, grade: 'Grade B', ...carry }, { ...kalanaur!, ...carry },
      ] },
    })
    await open(todayInIst(new Date('2026-11-29T18:29:00Z')))
    const check = [...host.querySelectorAll('button')].find((button) => button.textContent === en.checkMandis)!
    await act(async () => check.click())
    const results = host.querySelector('[aria-live]')!
    expect(results.textContent).toContain(`${en.staleMandis} 1Kalanaur`)
    expect(results.textContent).not.toContain('Tanda Urmur')

    await open(todayInIst(new Date('2026-11-29T18:31:00Z')))
    expect(results.textContent).toContain(`${en.staleMandis} 2Tanda Urmur`)
    expect(results.textContent).toContain('Kalanaur')
    expect(results.textContent).toContain(`${en.missingMandis} 4`)
    expect(readCoverage).toHaveBeenCalledTimes(1)
    expect(loadHealth).toHaveBeenCalledTimes(1)
  })

  it('leads with the last capture and next run, with technical details collapsed', async () => {
    vi.mocked(loadHealth).mockResolvedValue({
      manifest: { ...manifest, captureSha256: '93b48280c17730ce99a32961dde486f7ef55dc29825a1c8b0748935c26408edf' },
      report: complete, retrievedAt: retrieval, saved: false,
    })
    await open(manifest.arrivalDate, false, 'hi')
    const card = host.querySelector('.health-summary')!
    expect(card.querySelector('h2')?.textContent).toBe(hi.healthFresh)
    expect(card.querySelector('svg.lucide-check')).toBeTruthy()
    expect([...card.querySelectorAll('time')].map((time) => time.dateTime)).toEqual([manifest.fetchedAt, complete.nextAttemptAt])
    expect(card.textContent).toContain('देशभर के स्रोत में 609 मंडियाँ')
    expect(card.textContent).not.toContain(hi.sourceUpdate)
    const technical = host.querySelector<HTMLDetailsElement>('.health-technical')!
    expect(card.nextElementSibling).toBe(technical)
    expect(technical.open).toBe(false)
    expect(technical.querySelector('summary')?.textContent).toBe(hi.technicalDetails)
    expect(technical.textContent).toContain(hi.sourceUpdate)
    expect(technical.textContent).toContain(hi.receivedRows)
    expect(technical.querySelector('.release-id code')?.getAttribute('title')).toBe(manifest.releaseId)
  })

  it('copies the full release ID and reports the result', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { clipboard: { writeText } }))
    await open()
    const code = host.querySelector('.release-id code')!
    const button = host.querySelector<HTMLButtonElement>('.release-id button')!
    expect(code.textContent).toBe(manifest.releaseId.slice(0, 8))
    expect(code.getAttribute('title')).toBe(manifest.releaseId)
    expect(button.getAttribute('aria-label')).toBe(en.copyReleaseId)
    await act(async () => button.click())
    expect(writeText).toHaveBeenCalledWith(manifest.releaseId)
    expect(host.querySelector('[role="status"]')?.textContent).toBe(en.releaseCopied)
    writeText.mockRejectedValueOnce(new Error('Clipboard denied'))
    await act(async () => button.click())
    expect(host.querySelector('[role="status"]')?.textContent).toBe(en.releaseCopyError)
  })

  it.each([['failed', en.attemptFailed], ['partial', en.attemptPartial]] as const)(
    'keeps the last good release visible when the latest attempt is %s', async (status, label) => {
      vi.mocked(loadHealth).mockResolvedValue({
        manifest, report: { ...complete, status, receivedRows: 3, targetDate: '2026-11-30', reason: 'short capture' },
        retrievedAt: retrieval, saved: false,
      })
      await open('2026-11-30')
      expect(host.querySelectorAll('.chip')[0]?.textContent).toBe(label)
      expect(host.querySelectorAll('.chip')[1]?.textContent).toContain(en.stale)
      expect(host.textContent).toContain('short capture')
      expect(host.querySelector('.release-id code')?.getAttribute('title')).toBe(manifest.releaseId)
    },
  )

  it.each([
    ['en', en, 'Kalanaur', 'Tanda Urmur'],
    ['hi', hi, 'कलानौर', 'टांडा उरमुड़'],
  ] as const)('renders stale and missing-quote mandis separately in %s', async (language, t, reported, missing) => {
    const marketShard = release.markets.pb!
    vi.mocked(readCoverage).mockResolvedValue({
      marketShard,
      quoteShard: { ...release.quotes[0]!, quotes: [release.quotes[0]!.quotes[1]!] },
    })
    await open('2026-11-30', false, language)
    const check = [...host.querySelectorAll('button')].find((button) => button.textContent === t.checkMandis)!
    await act(async () => check.click())
    const results = host.querySelector('[aria-live]')?.textContent
    expect(results).toContain(`${t.staleMandis} 1${reported}`)
    expect(results).toContain(`${t.missingMandis} 5${missing}`)
  })

  it('labels a stale offline report with its retrieval time in Hindi', async () => {
    vi.mocked(loadHealth).mockResolvedValue({ manifest, report: complete, retrievedAt: retrieval, saved: true })
    await open('2026-11-30', true, 'hi')
    expect(host.textContent).toContain(hi.cachedReport)
    expect(host.textContent).toContain('IST')
    expect(host.textContent).toContain(hi.stale)
  })

  it('offers reconnect when there is no saved health report offline', async () => {
    vi.mocked(loadHealth).mockRejectedValue(new Error('Offline'))
    await open(manifest.arrivalDate, true)
    expect(host.querySelector('[role="alert"]')?.textContent).toContain(en.errorOfflineBody)
  })
})
