// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { loadHistory } from '../lib/published'
import Sparkline from './Sparkline'

vi.mock('../lib/published', () => ({ loadHistory: vi.fn() }))

it.each([
  [[], false],
  [[27], false],
  [[27, 28], false],
  [[27, 28, 28], false],
  [[27, 28, 29], true],
] as const)('checks the distinct history days %j before drawing a sparkline', async (dates, draws) => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const root = createRoot(host)
  const quote = release.quotes[0]!.quotes[0]!
  const days = dates.map((date, index) => ({ date: `2026-11-${date}`, min: 100, modal: 120 + index, max: 150 }))
  vi.mocked(loadHistory).mockResolvedValue({
    schemaVersion: 1, releaseId: release.manifest.releaseId, stateId: 'pb', cropId: 'radish', marketId: quote.marketId,
    throughDate: '2026-11-29', series: [{ variety: quote.variety, grade: quote.grade, days }],
  })
  try {
    await act(async () => root.render(<Sparkline manifest={release.manifest} stateId="pb" cropId="radish" quote={quote} />))
    expect(Boolean(host.querySelector('.sparkline path'))).toBe(draws)
  } finally {
    act(() => root.unmount())
    vi.unstubAllGlobals()
  }
})
