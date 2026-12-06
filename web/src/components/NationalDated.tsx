import type { V2Observation } from '../lib/contracts'
import type { V2Entry } from '../lib/published-v2'
import type { Formatters } from '../lib/format'
import type { Messages } from '../i18n/en'
import { fill } from '../i18n/fill'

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
    source === 'daily' && targetDate === latest.date)?.checkedAt ?? pointer.fetchedAt
  return <div className="national-dates meta" data-stale={pointer.arrivalDate < currentDate}>
    {latest.dayStatus === 'so_far' && <p>{fill(t.reportsSoFar, {
      date: format.shortDate(latest.date), time: format.istTime(checked),
    })}</p>}
    {final && <p>{fill(t.finalFeed, { date: format.shortDate(final.date) })}</p>}
    <p>{t.capture} · <time dateTime={pointer.fetchedAt}>{format.timestamp(pointer.fetchedAt)} IST</time></p>
    {saved && <p>{fill(t.cachedAsOf, { time: format.timestamp(new Date(checkedAt).toISOString()) })}</p>}
  </div>
}

export function ObservationDate({ row, format, t }: DatedProps & { row: V2Observation }) {
  const date = format.shortDate(row.arrivalDate)
  return <span className="national-observation meta">
    <time dateTime={row.arrivalDate}>{row.carriedForward ? fill(t.lastQuoteOn, { date }) : date}</time>
    {row.dailyOnly && <> · {t.dailyOnly}</>}
    <span>{t.capture} · <time dateTime={row.fetchedAt}>{format.timestamp(row.fetchedAt)} IST</time></span>
  </span>
}
