import Big from 'big.js'
import { shiftDate } from './calendar'
import type { HistoryDay, HistoryShard, Lot, Rules } from './contracts'
import { sameLot } from './market-data'

export type PriceDay = HistoryDay & { min: number; modal: number; max: number }

function observed(day: HistoryDay): day is PriceDay {
  return day.min !== null && day.modal !== null && day.max !== null
}

export function exactHistory(shard: HistoryShard, lot: Lot) {
  return shard.series.find((series) => sameLot(series, lot))?.days ?? []
}

export function chartSegments(days: readonly HistoryDay[]) {
  const segments: { index: number; day: PriceDay }[][] = []
  let current: (typeof segments)[number] = []
  days.forEach((day, index) => {
    if (!observed(day)) {
      current = []
      return
    }
    if (!current.length) segments.push(current)
    current.push({ day, index })
  })
  return segments
}

function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b)
  const middle = Math.floor(sorted.length / 2)
  const upper = new Big(sorted[middle]!)
  return sorted.length % 2 ? upper : upper.plus(sorted[middle - 1]!).times('0.5')
}

export function directionBand(days: readonly HistoryDay[], today: string, rules: Pick<Rules, 'minDaysPerWeek' | 'deadbandPct' | 'directionEnabled'>) {
  const dateSet = new Map(days.filter(observed).map((day) => [day.date, day.modal]))
  const prior = { from: shiftDate(today, -13), to: shiftDate(today, -7) }
  const recent = { from: shiftDate(today, -6), to: today }
  const samples = ({ from, to }: typeof prior) => [...dateSet].filter(([date]) => date >= from && date <= to).map(([, value]) => value)
  const earlier = samples(prior)
  const later = samples(recent)
  const windows = { prior: { ...prior, count: earlier.length }, recent: { ...recent, count: later.length } }
  const unavailable = { ...windows, label: 'insufficientHistory' as const, changePct: null }
  if (!dateSet.has(today) || earlier.length < rules.minDaysPerWeek || later.length < rules.minDaysPerWeek) return unavailable

  const base = median(earlier)
  if (base.lte(0)) return unavailable
  const change = median(later).minus(base).times(100)
  const boundary = base.times(rules.deadbandPct)
  return {
    ...windows,
    label: !rules.directionEnabled ? 'insufficientHistory' as const : change.gt(boundary) ? 'likelyUp' as const
      : change.lt(boundary.neg()) ? 'likelyDown' as const : 'likelyFlat' as const,
    changePct: Number(change.div(base)),
  }
}
