// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { loadHistory } from '../lib/published'
import Sparkline from './Sparkline'

vi.mock('../lib/published', () => ({ loadHistory: vi.fn() }))

it.each([0, 1, 2])('draws a sparkline only with drawable exact-lot history (%s price days)', async (count) => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const root = createRoot(host)
  const quote = release.quotes[0]!.quotes[0]!
  const days = Array.from({ length: count }, (_, index) => ({ date: `2026-11-${28 + index}`, min: 100, modal: 120 + index, max: 150 }))
  vi.mocked(loadHistory).mockResolvedValue({
    schemaVersion: 1, releaseId: release.manifest.releaseId, stateId: 'pb', cropId: 'radish', marketId: quote.marketId,
    throughDate: '2026-11-29', series: [{ variety: quote.variety, grade: quote.grade, days }],
  })
  try {
    await act(async () => root.render(<Sparkline manifest={release.manifest} stateId="pb" cropId="radish" quote={quote} />))
    expect(Boolean(host.querySelector('.sparkline path'))).toBe(count === 2)
  } finally {
    act(() => root.unmount())
    vi.unstubAllGlobals()
  }
})
