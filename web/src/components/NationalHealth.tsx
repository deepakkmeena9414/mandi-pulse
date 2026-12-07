import { useEffect, useRef, useState } from 'react'
import type { Manifest, V2ReleaseHealth } from '../lib/contracts'
import type { V2Entry } from '../lib/published-v2'
import { loadV2Comparison, loadV2Details } from '../lib/v2-reader'
import { asManifest } from '../lib/national-manifest'
import { fill } from '../i18n/fill'
import { CoverageDate } from './NationalDated'
import type { DatedProps } from './NationalDated'
import type { Messages } from '../i18n/en'
import './Health.css'

type Result = { dated?: V2Entry; coverage?: V2ReleaseHealth; report: V2Entry['health'] }

export default function NationalHealth({ entry, saved, offline, currentDate, format, t, onManifest }: DatedProps & {
  t: Messages
  entry?: V2Entry
  saved?: boolean
  offline: boolean
  currentDate: string
  onManifest: (value: Manifest) => void
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const [attempt, setAttempt] = useState(0)
  const [load, setLoad] = useState<{ attempt: number; entry?: V2Entry; value: Result }>()
  const value = load?.attempt === attempt && load.entry === entry ? load.value : undefined
  useEffect(() => { heading.current?.focus() }, [])
  useEffect(() => {
    let active = true
    void Promise.all([loadV2Comparison(), loadV2Details()]).then(async ([reader, detailsReader]) => {
      if (!active) return
      const refreshed = offline ? undefined : await reader.loadEntry().catch(() => undefined)
      // The mutable status may belong to a newer release than the comparison the farmer arrived from.
      const dated = entry ?? refreshed
      if (!active) return
      if (dated) onManifest(asManifest(dated))
      const details = dated ? await detailsReader.loadHealth(dated).catch(() => undefined) : undefined
      const report = offline ? dated?.health : refreshed?.health
      if (active) setLoad({ attempt, entry, value: { dated, coverage: details?.release, report: report ?? null } })
    }).catch(() => { if (active) setLoad({ attempt, entry, value: { report: null } }) })
    return () => { active = false }
  }, [entry, attempt, offline, onManifest])
  const dated = value?.dated ?? entry
  const report = value?.report
  const slotLabels = { ok: t.attemptOk, failed: t.attemptFailed, late: t.overdue, pending: t.loading }
  const feedLabels = { awaiting_final: t.awaitingFinal, ok: t.attemptOk, empty: t.attemptEmpty,
    partial: t.attemptPartial, failed: t.attemptFailed, unchanged: t.feedUnchanged }
  return <article className="health national stack">
    <header><h1 tabIndex={-1} ref={heading}>{t.health}</h1><a className="button" href="#/about">{t.about}</a></header>
    {dated && <section className="state-panel stack compact">
      <h2>{t.releaseCoverage}</h2>
      <CoverageDate entry={dated} {...{ currentDate, format, t }} saved={offline || saved} />
      {value?.coverage && <p>{fill(t.healthMarketCount, { count: format.number(value.coverage.reportingMarkets) })}</p>}
    </section>}
    {!value && <div className="skeleton" role="status" aria-busy="true"><span className="sr-only">{t.loading}</span></div>}
    {value && (!report || !value.coverage) && <section className="state-panel" role="alert">
      <h2>{t.healthError}</h2><p>{offline ? t.errorOfflineBody : t.errorBody}</p>
      <button className="button" onClick={() => setAttempt(attempt + 1)}>{t.retry}</button>
    </section>}
    {report && <section className="state-panel stack compact">
      <h2>{offline ? t.cachedReport : t.healthLast}</h2>
      <p>{slotLabels[report.dueSlot.status]} · <time dateTime={report.dueSlot.scheduledAt}>{format.timestamp(report.dueSlot.scheduledAt)} IST</time></p>
      {!!report.incidents.length && <p>{t.updateFailed}</p>}
      <ul className="stack compact" role="list">{report.feeds.map(({ source, targetDate, checkedAt, status }) =>
        <li key={source + targetDate}>{source === 'daily' ? t.dailyFeed : t.historicalFeed} · {format.shortDate(targetDate)}
          {' · '}{feedLabels[status]} · <time dateTime={checkedAt}>{format.timestamp(checkedAt)} IST</time></li>)}</ul>
    </section>}
  </article>
}
