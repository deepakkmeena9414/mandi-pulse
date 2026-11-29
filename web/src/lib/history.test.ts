import { describe, expect, it } from 'vitest'
import { trailingDates } from './calendar'
import type { HistoryDay, HistoryShard } from './contracts'
import { chartSegments, directionBand, exactHistory } from './history'

const today = '2026-11-29'
const days = trailingDates(today, 14)
const rules = { minDaysPerWeek: 4, deadbandPct: 3, directionEnabled: true }
function prices(date: string, price: number | null): HistoryDay {
  return { date, min: price, modal: price, max: price }
}
function weekly(prior: number, latest: number) {
  return days.map((date, index) => prices(date, index < 7 ? prior : latest))
}

describe('exact lot chart data', () => {
  it('splits a line at each missing date and keeps a lone point with its calendar index', () => {
    const input = [null, 1200, null, 1400, 1600, null].map((value, i) => prices(days[i]!, value))
    expect(chartSegments(input).map((segment) => segment.map(({ index }) => index))).toEqual([[1], [3, 4]])
    expect(chartSegments(input.slice(0, 3))).toMatchObject([[{ index: 1, day: { modal: 1200 } }]])
    expect(chartSegments([input[0]!])).toEqual([])
  })

  it('preserves the exact source variety and grade', () => {
    const gradeA = { variety: 'Raddish', grade: 'Grade A' }
    const gradeB = { ...gradeA, grade: 'Grade B' }
    const shard: HistoryShard = {
      schemaVersion: 1, releaseId: 'a', stateId: 'pb', cropId: 'radish', marketId: 'pb-kalanaur', throughDate: today,
      series: [{ ...gradeB, days: weekly(500, 400) }, { ...gradeA, days: weekly(1200, 1700) }],
    }
    expect(exactHistory(shard, gradeA)).toEqual(weekly(1200, 1700))
    expect(exactHistory(shard, { ...gradeA, variety: 'Radish' })).toEqual([])
  })
})

describe('direction gate', () => {
  it.each([[970, 'likelyFlat'], [1030, 'likelyFlat'], [969.99, 'likelyDown'], [1030.01, 'likelyUp']])(
    'uses exact inclusive boundaries for a recent median of %s', (value, label) => {
      expect(directionBand(weekly(1000, value), today, rules).label).toBe(label)
    },
  )

  it('requires four distinct days per week and a fresh quote on the anchor day', () => {
    const series = weekly(1000, 1100)
    const sparse = series.filter((_, index) => [0, 1, 2, 7, 8, 9, 13].includes(index))
    expect(directionBand([...sparse, sparse[0]!], today, rules).label).toBe('insufficientHistory')
    expect(directionBand(series.slice(0, -1), today, rules).changePct).toBeNull()
    expect(directionBand([], today, rules).label).toBe('insufficientHistory')
    expect(directionBand(weekly(0, 1100), today, rules).label).toBe('insufficientHistory')
    const enough = series.filter((_, index) => [0, 1, 2, 3, 7, 8, 9, 13].includes(index))
    expect(directionBand(enough, today, rules)).toMatchObject({
      label: 'likelyUp', prior: { count: 4 }, recent: { count: 4 },
    })
  })

  it('honours configured thresholds and withholds likely labels until validation enables them', () => {
    const series = weekly(1000, 1040)
    expect(directionBand(series, today, { ...rules, deadbandPct: 4 }).label).toBe('likelyFlat')
    expect(directionBand(series, today, { ...rules, directionEnabled: false })).toMatchObject({
      label: 'outlookUnavailable', changePct: 4, prior: { count: 7 }, recent: { count: 7 },
    })
  })
})
