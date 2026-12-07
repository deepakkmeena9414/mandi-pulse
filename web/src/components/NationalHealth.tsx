import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Manifest, V2ReleaseHealth } from '../lib/contracts'
import type { V2Entry } from '../lib/published-v2'
import { loadV2Comparison, loadV2Details } from '../lib/v2-reader'
import { asManifest } from '../lib/national-manifest'
import { fill } from '../i18n/fill'
import { CoverageDate } from './NationalDated'
import type { DatedProps } from './NationalDated'
import type { Messages } from '../i18n/en'
import './Health.css'

type Result = { dated?: V2Entry; coverage?: V2ReleaseHealth; report: V2Entry['health']; saved?: boolean; liveStatus?: boolean }

export default function NationalHealth({ entry, saved, offline, currentDate, format, t, onManifest }: DatedProps & {
  t: Messages
  entry?: V2Entry
  saved?: boolean
  offline: boolean
  currentDate: string
  onManifest: (value: Manifest) => void
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const retryFocused = useRef(false)
  const [attempt, setAttempt] = useState(0)
  const [load, setLoad] = useState<{ attempt: number; entry?: V2Entry; value: Result }>()
  const value = load?.attempt === attempt && load.entry === entry ? load.value : undefined
  const latest = value ?? load?.value
  const showRetry = latest && (!latest.coverage || !latest.report || (!offline && latest.liveStatus === false))
  useEffect(() => { heading.current?.focus() }, [])
  useLayoutEffect(() => {
    if (!showRetry && retryFocused.current && document.activeElement === document.body) heading.current?.focus()
  }, [showRetry])
  useEffect(() => {
    let active = true
    void Promise.all([loadV2Comparison(), loadV2Details()]).then(async ([reader, detailsReader]) => {
      if (!active) return
      const checked = offline ? Promise.resolve(undefined) : reader.loadEntry().catch(() => undefined)
      const dated = entry ?? await checked
      if (!active) return
      if (dated) onManifest(asManifest(dated))
      const details = dated ? await detailsReader.loadHealth(dated).catch(() => undefined) : undefined
      const cachedReport = dated?.health ?? details?.status ?? null
      const show = (report: Result['report'], saved?: boolean, liveStatus?: boolean) => {
        if (active) setLoad((current) => ({
          attempt, entry, value: { dated, coverage: details?.release, report, saved,
            liveStatus: liveStatus ?? (current?.value.liveStatus === false ? false : undefined) },
        }))
      }
      if (entry && cachedReport) show(cachedReport, saved)
      // Current slot status is independent of the immutable coverage shown above it.
      const refreshed = await checked
      show(refreshed?.health ?? cachedReport, saved || !refreshed, Boolean(refreshed?.health))
    }).catch(() => { if (active) setLoad({ attempt, entry, value: { report: null } }) })
    return () => { active = false }
  }, [entry, attempt, offline, saved, onManifest])
  const dated = value?.dated ?? entry
  const report = value?.report
  const cached = offline || (value?.saved ?? saved)
  const slotLabels = { ok: t.attemptOk, failed: t.attemptFailed, late: t.overdue, pending: t.loading }
  const feedLabels = { awaiting_final: t.awaitingFinal, ok: t.attemptOk, empty: t.attemptEmpty,
    partial: t.attemptPartial, failed: t.attemptFailed, unchanged: t.feedUnchanged }
  return <article className="health national stack">
    <header><h1 tabIndex={-1} ref={heading}>{t.health}</h1><a className="button" href="#/about">{t.about}</a></header>
    {dated && <section className="state-panel stack compact">
      <h2>{t.releaseCoverage}</h2>
      <CoverageDate entry={dated} {...{ currentDate, format, t }} saved={cached} />
      {value?.coverage && <p>{fill(t.healthMarketCount, { count: format.number(value.coverage.reportingMarkets) })}</p>}
    </section>}
    {!value && <div className="skeleton" role="status" aria-busy="true"><span className="sr-only">{t.loading}</span></div>}
    {showRetry && <section className="state-panel" role="alert">
      <h2>{t.healthError}</h2><p>{offline ? t.errorOfflineBody : t.errorBody}</p>
      <button className="button" onFocus={() => { retryFocused.current = true }}
        onBlur={({ relatedTarget }) => { if (relatedTarget) retryFocused.current = false }}
        onClick={() => setAttempt(attempt + 1)}>{t.retry}</button>
    </section>}
    {report && <section className="state-panel stack compact">
      <h2>{value?.liveStatus ? t.healthLast : t.cachedReport}</h2>
      <p>{slotLabels[report.dueSlot.status]} · <time dateTime={report.dueSlot.scheduledAt}>{format.timestamp(report.dueSlot.scheduledAt)} IST</time></p>
      {!!report.incidents.length && <p>{t.updateFailed}</p>}
      <ul className="stack compact" role="list">{report.feeds.map(({ source, targetDate, checkedAt, status }) =>
        <li key={source + targetDate}>{source === 'daily' ? t.dailyFeed : t.historicalFeed} · {format.shortDate(targetDate)}
          {' · '}{feedLabels[status]} · <time dateTime={checkedAt}>{format.timestamp(checkedAt)} IST</time></li>)}</ul>
    </section>}
  </article>
}
