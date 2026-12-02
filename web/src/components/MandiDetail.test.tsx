// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { en } from '../i18n/en'
import { hi } from '../i18n/hi'
import { formatters } from '../lib/format'
import { loadHistory } from '../lib/published'
import { MandiDetail } from './MandiDetail'

vi.mock('../lib/published', () => ({ loadHistory: vi.fn() }))
vi.mock('./HistoryChart', () => { throw new Error('Chart module unavailable') })

it('keeps the current quote and dated price table when the lazy chart chunk rejects', async () => {
  const market = release.markets.pb!.markets[0]!
  const quote = release.quotes[0]!.quotes[0]!
  const date = release.manifest.arrivalDate
  vi.mocked(loadHistory).mockResolvedValue({
    schemaVersion: 1, releaseId: release.manifest.releaseId, marketId: market.id, cropId: 'radish', stateId: 'pb',
    throughDate: date,
    series: [{ variety: quote.variety, grade: quote.grade, days: [{ date, min: quote.min, modal: quote.modal, max: quote.max }] }],
  })
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const root = createRoot(host, { onCaughtError: () => {} })
  try {
    await act(async () => root.render(<MandiDetail
      release={release} district={release.catalogue.districts[0]!} cropId="radish" market={market} quote={quote}
      estimate={undefined} lotName="Radish ·Grade A" origin="" feeSource="" currentDate={date} language="en" format={formatters('en')} t={en}
    />))
    await vi.waitFor(() => expect(host.querySelector('[role="status"]')?.textContent).toBe('Price chart unavailable.'))
    expect(host.querySelector('h1')?.textContent).toBe('Tanda Urmur mandi')
    expect(host.querySelector('.chip .sep')).toBeTruthy()
    expect(host.querySelector('.detail-prices h2')?.textContent).toContain('₹1,200')
    const actions = host.querySelector('.detail-actions')!
    expect(actions).toBe(host.querySelector('.detail-content')?.lastElementChild)
    const directions = actions.querySelector('a')!
    expect(directions.textContent).toBe(en.directionsSearch)
    expect(directions.href).toBe('https://www.google.com/maps/search/?api=1&query=Tanda+Urmur+mandi+Hoshiarpur')
    const table = host.querySelector('details')!
    act(() => table.querySelector('summary')!.click())
    expect(table.open).toBe(true)
    expect(table.querySelector('time')?.dateTime).toBe(date)
    expect(table.querySelector('tbody')?.textContent).toContain('₹1,200')
  } finally {
    act(() => root.unmount())
    vi.unstubAllGlobals()
  }
})

it('uses only Hindi place names in the Hindi detail heading', async () => {
  vi.mocked(loadHistory).mockRejectedValue(new Error('History unavailable'))
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const root = createRoot(host)
  try {
    await act(async () => root.render(<MandiDetail release={release} district={release.catalogue.districts[0]!}
      cropId="radish" market={release.markets.pb!.markets[0]!} quote={release.quotes[0]!.quotes[0]!}
      estimate={undefined} lotName="मूली" origin="" feeSource="" currentDate={release.manifest.arrivalDate}
      language="hi" format={formatters('hi')} t={hi} />))
    expect(host.querySelector('.detail-heading')?.textContent).toContain('टांडा उरमुड़ मंडी')
    expect(host.querySelector('.detail-heading')?.textContent).toContain('होशियारपुर, पंजाब')
    expect(host.querySelector('.detail-heading')?.textContent).not.toMatch(/[a-z]/i)
  } finally {
    act(() => root.unmount())
    vi.unstubAllGlobals()
  }
})
