import type { V2Observation } from '../lib/contracts'
import type { V2Entry } from '../lib/published-v2'
import type { Formatters } from '../lib/format'
import type { ComparisonMessages as Messages } from '../i18n/en-comparison'
import { fill } from '../i18n/fill'
import { SeparatedText, TextSep } from './Sep'

export type DatedProps = { format: Formatters; t: Messages }

export function CoverageDate({ entry, currentDate, saved, format, t }: DatedProps & {
  entry: V2Entry
  currentDate: string
  saved?: boolean
}) {
  const { pointer, health, checkedAt } = entry
  const latest = pointer.days.at(-1)!
  const final = [...pointer.days].reverse().find(({ dayStatus }) => dayStatus === 'final')
  const checked = health?.feeds.find(({ source, targetDate }) =>
    source === 'daily' && targetDate === latest.date)?.checkedAt
  return <div className="national-dates meta" data-stale={pointer.arrivalDate < currentDate}>
    {latest.dayStatus === 'so_far' && <p><SeparatedText literal text={fill(checked ? t.reportsSoFar : t.reportsSoFarUnchecked, {
      date: format.shortDate(latest.date), time: checked ? format.istTime(checked) : '',
    })} /></p>}
    {final && <p><SeparatedText literal text={fill(t.finalFeed, { date: format.shortDate(final.date) })} /></p>}
    <p>{t.capture}<TextSep /><time dateTime={pointer.fetchedAt}>{format.timestamp(pointer.fetchedAt)} IST</time></p>
    {saved && <p>{fill(t.cachedAsOf, { time: format.timestamp(new Date(checkedAt).toISOString()) })}</p>}
  </div>
}

export function ObservationDate({ row, format, t }: DatedProps & { row: V2Observation }) {
  const date = format.shortDate(row.arrivalDate)
  return <span className="national-observation meta">
    <time dateTime={row.arrivalDate}>{row.carriedForward ? fill(t.lastQuoteOn, { date }) : date}</time>
    {row.flags.includes('seed_example_only') && <><TextSep />{t.seedExample}</>}
    {row.dailyOnly && <><TextSep />{t.dailyOnly}</>}
    <span>{t.capture}<TextSep /><time dateTime={row.fetchedAt}>{format.timestamp(row.fetchedAt)} IST</time></span>
  </span>
}
