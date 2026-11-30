// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { en } from '../i18n/en'
import { hi } from '../i18n/hi'
import { formatters } from '../lib/format'
import { referenceRings } from '../lib/schematic'
import { MarketMap } from './MarketMap'

it('rounds the displayed scale up to include the farthest distance', () => {
  expect(referenceRings(29)).toEqual([15, 30])
  expect(referenceRings(50)).toEqual([25, 50])
  expect(referenceRings(88)).toEqual([50, 100])
  expect(referenceRings(116)).toEqual([75, 150])
  expect(referenceRings(151)).toEqual([100, 200])
})

it.each([
  ['en', en, '75 and 150 km reference rings'],
  ['hi', hi, '75 और 150 किमी के घेरे'],
] as const)('labels the scale and links every numbered marker in %s', (language, t, header) => {
  const district = { ...release.catalogue.districts[0]!, anchor: [75, 23] as const }
  const market = release.markets.pb!.markets[0]!
  const markets = Array.from({ length: 6 }, (_, index) => ({
    market: { ...market, id: `market-${index}`, gate: [75 + .1 * index, 23] as const },
    price: 1000, winner: false, net: true, oneWayKm: 88 + index * 5.6,
  }))
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const root = createRoot(host)
  try {
    act(() => root.render(<MarketMap district={district} districts={[district]} markets={markets}
      language={language} format={formatters(language)} t={t} cropName="Soybean" freshness="" arrivalDate="2026-11-29" />))
    expect(host.querySelector('.map-heading .eyebrow')?.textContent).toBe(header)
    expect([...host.querySelectorAll('.map-ring-label')].map((label) => label.textContent)).toEqual([`150 ${t.km}`, `75 ${t.km}`])
    const pins = [...host.querySelectorAll('.map-pin')]
    const legend = [...host.querySelectorAll('.map-legend a')]
    expect(legend).toHaveLength(6)
    for (const [index, link] of legend.entries()) {
      expect(link.textContent).toBe(`${index + 1}${market.names[language]}`)
      expect(link.getAttribute('href')).toBe(pins[index]?.getAttribute('href'))
    }
  } finally {
    act(() => root.unmount())
    vi.unstubAllGlobals()
  }
})
