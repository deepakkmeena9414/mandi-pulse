// @vitest-environment jsdom
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { en } from '../i18n/en'
import { hi } from '../i18n/hi'
import { formatters } from '../lib/format'
import { trailingDates } from '../lib/calendar'
import HistoryChart from './HistoryChart'

it('shows one point and rounded bounds for a single ₹1,700 quote among missing days', () => {
  const days = trailingDates('2026-11-29').map((date) => {
    const price = date === '2026-11-29' ? 1700 : null
    return { date, min: price, modal: price, max: price }
  })
  const host = document.createElement('div')
  host.innerHTML = renderToStaticMarkup(<HistoryChart days={days} format={formatters('hi')} t={hi} />)
  expect(host.querySelectorAll('.chart-point')).toHaveLength(1)
  expect(host.querySelector('.chart-modal')).toBeNull()
  expect(host.querySelector('figcaption')?.textContent).toContain(hi.singleDayChart)
  expect([...host.querySelectorAll('.chart-axis span')].map((label) => label.textContent)).toEqual(['₹1,730', '₹1,670'])
})

it('labels the padded price scale for the ₹1,200–₹1,201 history', () => {
  const days = [
    { date: '2026-11-28', min: 1200, modal: 1200, max: 1200 },
    { date: '2026-11-29', min: 1201, modal: 1201, max: 1201 },
  ]
  const host = document.createElement('div')
  host.innerHTML = renderToStaticMarkup(<HistoryChart days={days} format={formatters('en')} t={en} />)
  expect([...host.querySelectorAll('.chart-axis span')].map((label) => label.textContent)).toEqual(['₹1,202', '₹1,199'])
  expect(host.querySelector('.chart-modal')?.getAttribute('points')).toBe('10,71 310,39')
})

it('keeps both ₹1,000 points unobscured around the 28 November gap', () => {
  const days = trailingDates('2026-11-29').map((date) => {
    const price = date === '2026-11-27' || date === '2026-11-29' ? 1000 : null
    return { date, min: price, modal: price, max: price }
  })
  const host = document.createElement('div')
  host.innerHTML = renderToStaticMarkup(<HistoryChart days={days} format={formatters('en')} t={en} />)
  expect(host.querySelectorAll('svg .chart-point')).toHaveLength(2)
  expect(host.textContent).toContain(en.noQuoteDay)
  expect(host.querySelector('svg .chart-gap')).toBeNull()
})
