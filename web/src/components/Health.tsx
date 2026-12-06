import { loadV2Reader } from '../lib/v2-reader'
import { CoverageDate } from './NationalDated'
import type { V2Entry } from '../lib/published-v2'
import { Check, Copy } from 'lucide-react'
import { Sep, SeparatedText } from './Sep'
import { useEffect, useRef, useState } from 'react'
import type { Catalogue, Language, Manifest, Names } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import type { Messages } from '../i18n/en'
import { allQuotes } from '../lib/market-data'
import { firstOpenSelection, loadBundle, loadCatalogue, loadHealth, readCoverage } from '../lib/published'
import type { HealthSnapshot } from '../lib/published'
import { fill } from '../i18n/fill'
import './Health.css'

type Props = { currentDate: string; offline: boolean; language: Language; format: Formatters; t: Messages; onCatalogue?: (catalogue: Catalogue) => void }

// Distinct (state, district, market) tuples in the saved Understand capture.
// The current health payload only has per-crop counts, which can overlap.
const captureMarkets: Readonly<Record<string, number>> = {
  '93b48280c17730ce99a32961dde486f7ef55dc29825a1c8b0748935c26408edf': 609,
}

function reasonLabels(t: Messages): Record<string, string> {
  return {
    exact_duplicate: t.reasonDuplicate, equivalent_quote: t.reasonEquivalent, missing_identity: t.reasonIdentity,
    wrong_arrival_date: t.reasonWrongDate, invalid_arrival_date: t.reasonDate, negative_price: t.reasonNegative,
    impossible_range: t.reasonRange, modal_below_100: t.reasonLow, invalid_price: t.reasonPrice,
    conflicting_business_key: t.reasonConflict,
  }
}

export function Health({ currentDate, offline, language, format, t, onCatalogue }: Props) {
  const heading = useRef<HTMLHeadingElement>(null)
  const [snapshot, setSnapshot] = useState<(HealthSnapshot & { catalogue: Catalogue | null }) | 'error' | null>(null)
  const [retry, setRetry] = useState(0)
  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [])
  useEffect(() => {
    let active = true
    loadHealth().then(async (health) => {
      if (!active) return
      const catalogue = health.manifest ? await loadCatalogue(health.manifest).catch(() => null) : null
      if (!active) return
      setSnapshot({ ...health, catalogue })
      if (catalogue) onCatalogue?.(catalogue)
    }, () => { if (active) setSnapshot('error') })
    return () => { active = false }
  }, [offline, retry, onCatalogue])

  const timestamp = (value: string | null) => value
    ? <time dateTime={value}>{format.timestamp(value).replace(/ (am|pm)$/i, '\u00a0$1')}{'\u00a0IST'}</time>
    : t.unknown
  const count = (value: number | null) => value == null ? t.unknown : format.number(value)
  const report = snapshot && snapshot !== 'error' ? snapshot.report : null
  const catalogue = snapshot && snapshot !== 'error' ? snapshot.catalogue : null
  const last = report?.lastComplete
  const reasons = reasonLabels(t)
  const overdue = report && Date.now() > Date.parse(report.nextAttemptAt) + 3_600_000
  const statusLabels = { ok: t.attemptOk, failed: t.attemptFailed, partial: t.attemptPartial, empty: t.attemptEmpty }
  const retained = report?.reason === 'same_day_thinner_capture'
  const fresh = last?.arrivalDate === currentDate
  const marketCount = snapshot && snapshot !== 'error' && snapshot.manifest?.captureSha256
    ? captureMarkets[snapshot.manifest.captureSha256] : undefined
  const summaryTime = (value: string) => <time dateTime={value}>{format.shortTimestamp(value)}</time>
  return <article className="health stack">
    <header>
      <h1 ref={heading} tabIndex={-1}>{t.health}</h1>
      <a className="button" href="#/about">{t.about}</a>
    </header>
    {snapshot === null && <p className="state-panel" role="status">{t.loading}</p>}
    {snapshot === 'error' && <section className="state-panel" role="alert">
      <h2>{t.healthError}</h2><p>{offline ? t.errorOfflineBody : t.errorBody}</p>
      <button className="button" onClick={() => { setSnapshot(null); setRetry(retry + 1) }}>{t.retry}</button>
    </section>}
    {report && snapshot && snapshot !== 'error' && <>
      {snapshot.saved && <p className="notice">{t.cachedReport}<Sep />{timestamp(new Date(snapshot.retrievedAt).toISOString())}</p>}
      <section className="state-panel health-summary">
        <h2>{fresh ? t.healthFresh : last ? last.arrivalDate < currentDate ? t.stale : t.future : t.noLastGood}
          {fresh && report.status === 'ok' && <Check size={20} aria-hidden="true" />}
        </h2>
        {last && <p>{t.healthLast}<Sep />{summaryTime(last.fetchedAt)}</p>}
        <p>{t.healthNext}<Sep />{summaryTime(report.nextAttemptAt)}</p>
        {marketCount !== undefined && <p>{fill(t.healthMarketCount, { count: format.number(marketCount) })}</p>}
        {!!report.carriedForwardQuotes && <p>{t.carriedQuotes}<Sep />{format.number(report.carriedForwardQuotes)}</p>}
        {retained && <p className="notice">{t.retainedCapture}</p>}
        {report.status !== 'ok' && <p className="notice">{statusLabels[report.status]}</p>}
        {overdue && <p className="notice">{t.healthOverdue}</p>}
      </section>
      <details className="health-technical">
        <summary>{t.technicalDetails}</summary>
        <div className="stack">
          <section className="state-panel">
            <h2>{t.lastAttempt}</h2>
            <p className="chip" data-stale={report.status !== 'ok'}>{statusLabels[report.status]}</p>
            {overdue && <p className="notice">{t.overdue}</p>}
            <dl className="metrics-grid health-metrics">
              <div><dt>{t.attemptTime}</dt><dd>{timestamp(report.attemptedAt)}</dd></div>
              <div><dt>{t.targetDate}</dt><dd>{format.date(report.targetDate)}</dd></div>
              <div><dt>{t.sourceUpdate}</dt><dd>{timestamp(report.sourceUpdatedAt)}</dd></div>
              <div><dt>{t.nextAttempt}</dt><dd>{timestamp(report.nextAttemptAt)}</dd></div>
              <div><dt>{t.receivedRows}</dt><dd>{count(report.receivedRows)}</dd></div>
              <div><dt>{t.expectedRows}</dt><dd>{count(report.expectedRows)}</dd></div>
            </dl>
            {report.reason && !retained && <p className="meta">{t.attemptReason}<Sep /><code lang="en">{report.reason}</code></p>}
          </section>
          <section className="state-panel">
            <h2>{t.lastGood}</h2>
            {last ? <>
              <p className="chip" data-stale={last.arrivalDate < currentDate}>
                {last.arrivalDate === currentDate ? t.fresh : last.arrivalDate < currentDate ? t.stale : t.future}<Sep />{format.date(last.arrivalDate)}
              </p>
              <dl className="metrics-grid health-metrics">
                <div><dt>{t.capture}</dt><dd>{timestamp(last.fetchedAt)}</dd></div>
                <div><dt>{t.sourceUpdate}</dt><dd>{timestamp(snapshot.manifest?.sourceUpdatedAt ?? null)}</dd></div>
              </dl>
              <ReleaseId key={last.releaseId} id={last.releaseId} t={t} />
              {report.quality && <dl className="metrics-grid health-metrics">
                <div><dt>{t.rawRows}</dt><dd>{count(report.quality.raw)}</dd></div>
                <div><dt>{t.screenedRows}</dt><dd>{count(report.quality.screened)}</dd></div>
                <div><dt>{t.excludedRows}</dt><dd>{count(report.quality.excluded)}</dd></div>
              </dl>}
              {report.quality && <details className="full">
                <summary>{t.exclusionReasons}</summary>
                <p className="meta">{t.reasonOverlap}</p>
                <dl className="metrics-grid health-metrics">{Object.entries(report.quality.reasons).map(([reason, total]) =>
                  <div key={reason}><dt>{Object.hasOwn(reasons, reason) ? reasons[reason] : reason}</dt><dd>{count(total)}</dd></div>)}</dl>
                {!Object.keys(report.quality.reasons).length && <p>{t.noExclusions}</p>}
              </details>}
            </> : <p>{t.noLastGood}</p>}
            <details className="full">
              <summary>{t.missingDates}<span>{count(report.missingDates.length)}</span></summary>
              <p className="meta"><SeparatedText text={report.missingDates.map(format.date).join(' · ') || t.noGaps} /></p>
            </details>
          </section>
          {last && <section className="state-panel">
            <h2>{t.coverage}</h2>
            <div className="table-scroll full" role="region" aria-label={t.coverage} tabIndex={0}>
              <table>
                <thead><tr>{[t.state, t.crop, t.markets, t.groups, t.matchedQuotes, t.positivePairs].map((label) =>
                  <th key={label} scope="col">{label}</th>)}</tr></thead>
                <tbody>{report.coverage.map((row) => <tr key={`${row.stateId}/${row.cropId}`}>
                  <td>{catalogue?.states.find(({ id }) => id === row.stateId)?.names[language] ?? row.stateId}</td>
                  <th scope="row">{catalogue?.crops.find(({ id }) => id === row.cropId)?.names[language] ?? row.cropId}</th>
                  <td>{count(row.markets)}</td><td>{count(row.groups)}</td><td>{count(row.matchedQuotes)}</td><td>{count(row.positiveLocalPairs)}</td>
                </tr>)}</tbody>
              </table>
            </div>
          </section>}
          {snapshot.manifest && catalogue && <MarketCoverage key={snapshot.manifest.releaseId}
            manifest={snapshot.manifest} {...{ catalogue, currentDate, language, format, t, offline }} />}
        </div>
      </details>
    </>}
  </article>
}

function ReleaseId({ id, t }: { id: string; t: Messages }) {
  const [status, setStatus] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(id)
      setStatus(t.releaseCopied)
    } catch {
      setStatus(t.releaseCopyError)
    }
  }
  return <>
    <div className="meta release-id">
      <span>{t.releaseId}</span>
      <code title={id}>{id.slice(0, 8)}</code>
      <button className="button" aria-label={t.copyReleaseId} title={t.copyReleaseId} onClick={() => void copy()}>
        <Copy size={18} aria-hidden="true" />
      </button>
    </div>
    <span className={status ? 'meta' : 'sr-only'} role="status">{status}</span>
  </>
}

function MarketCoverage({ manifest, catalogue, currentDate, language, t, format, offline }: Props & { manifest: Manifest; catalogue: Catalogue }) {
  const [marketStatus, setMarketStatus] = useState<{
    quoted: { names: Names; latestQuoteDate: string }[]; missing: Names[]; coveredCount: number
  } | 'loading' | 'error' | null>(null)
  const defaultSelection = firstOpenSelection(catalogue)
  const defaultState = catalogue.districts.find(({ id }) => id === defaultSelection.districtId)?.stateId
  const [stateId, setStateId] = useState(defaultState ?? catalogue.states[0]?.id ?? '')
  const [cropId, setCropId] = useState(catalogue.crops.some(({ id }) => id === defaultSelection.cropId) ? defaultSelection.cropId : catalogue.crops[0]?.id ?? '')
  const crops = catalogue.crops.filter((crop) => crop.stateIds.includes(stateId))
  const selectedCrop = crops.some(({ id }) => id === cropId) ? cropId : crops[0]?.id ?? ''
  const nameList = (names: readonly Names[]) => <SeparatedText text={names.map((label) => label[language]).join(' · ') || t.none} />
  const older = typeof marketStatus === 'object' && marketStatus
    ? marketStatus.quoted.filter(({ latestQuoteDate }) => latestQuoteDate < currentDate).map(({ names }) => names) : []
  async function check() {
    setMarketStatus('loading')
    try {
      const { marketShard, quoteShard } = await readCoverage(manifest, catalogue, stateId, selectedCrop).catch(async (error: unknown) => {
        if (stateId !== defaultState || selectedCrop !== defaultSelection.cropId) throw error
        const { release } = await loadBundle(defaultSelection)
        const marketShard = release.markets[stateId]
        const quoteShard = release.quotes[0]
        if (release.manifest.releaseId !== manifest.releaseId || !marketShard || !quoteShard) throw error
        return { marketShard, quoteShard }
      })
      const latestDates = new Map<string, string>()
      for (const { marketId, arrivalDate = quoteShard.arrivalDate } of allQuotes(quoteShard)) {
        if (arrivalDate > (latestDates.get(marketId) ?? '')) latestDates.set(marketId, arrivalDate)
      }
      const covered = marketShard.markets.filter((market) => market.channel === 'wholesale' && market.cropIds.includes(selectedCrop))
      const quoted = marketShard.markets.flatMap(({ id, names }) => {
        const latestQuoteDate = latestDates.get(id)
        return latestQuoteDate ? [{ names, latestQuoteDate }] : []
      })
      const missing = covered.filter(({ id }) => !latestDates.has(id)).map(({ names }) => names)
      setMarketStatus({ quoted, missing, coveredCount: covered.length })
    } catch {
      setMarketStatus('error')
    }
  }
  return <section className="state-panel full">
    <h2>{t.marketStatus}</h2>
    <p className="meta">{t.marketStatusNote}<Sep />{format.date(manifest.arrivalDate)}</p>
    <div className="metrics-grid full">
      <label>{t.state}<select value={stateId} disabled={marketStatus === 'loading'} onChange={(event) => {
        setStateId(event.target.value); setMarketStatus(null)
      }}>
        {catalogue.states.map(({ id, names }) => <option key={id} value={id}>{names[language]}</option>)}
      </select></label>
      <label>{t.crop}<select value={selectedCrop} disabled={marketStatus === 'loading'} onChange={(event) => {
        setCropId(event.target.value); setMarketStatus(null)
      }}>
        {crops.map(({ id, names }) => <option key={id} value={id}>{names[language]}</option>)}
      </select></label>
    </div>
    <button className="button" disabled={marketStatus === 'loading' || !selectedCrop} onClick={() => void check()}>{t.checkMandis}</button>
    <div aria-live="polite">
      {marketStatus === 'loading' ? <p>{t.loading}</p> : marketStatus === 'error' ? <p>{offline ? t.errorOfflineBody : t.error}</p> : marketStatus && <>
        <h3>{t.staleMandis}<Sep />{format.number(older.length)}</h3>
        <p className="meta">{nameList(older)}</p>
        <h3>{t.missingMandis}{marketStatus.coveredCount > 0 && <><Sep />{format.number(marketStatus.missing.length)}</>}</h3>
        <p className="meta">{marketStatus.coveredCount > 0 ? nameList(marketStatus.missing) : t.noVerifiedMandis}</p>
      </>}
    </div>
  </section>
}

export function NationalHealth({ entry, offline, currentDate, format, t }: {
  entry?: V2Entry
  offline: boolean
  currentDate: string
  format: Formatters
  t: Messages
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const [attempt, setAttempt] = useState(0)
  const [load, setLoad] = useState<{ attempt: number; value: NationalHealthResult | 'error' }>()
  const value = load?.attempt === attempt ? load.value : undefined
  const current = value && value !== 'error' ? value : undefined
  useEffect(() => { heading.current?.focus() }, [])
  useEffect(() => {
    let active = true
    void loadV2Reader().then(async (reader) => {
      const base = entry ?? await reader.loadEntry()
      if (!active) return
      const details = await reader.loadHealth(base).catch(() => null)
      if (active) setLoad({ attempt, value: { entry: base, details } })
    }).catch(() => { if (active) setLoad({ attempt, value: 'error' }) })
    return () => { active = false }
  }, [entry, attempt, offline])
  const datedEntry = current?.entry ?? entry
  const report = current?.details?.status ?? datedEntry?.health
  const slotLabels = { ok: t.attemptOk, failed: t.attemptFailed, late: t.overdue, pending: t.loading }
  const feedLabels = { awaiting_final: t.awaitingFinal, ok: t.attemptOk, empty: t.attemptEmpty,
    partial: t.attemptPartial, failed: t.attemptFailed, unchanged: t.feedUnchanged }
  return <article className="health national stack">
    <header><h1 tabIndex={-1} ref={heading}>{t.health}</h1><a className="button" href="#/about">{t.about}</a></header>
    {datedEntry && <CoverageDate entry={datedEntry} {...{ currentDate, format, t }} saved={offline} />}
    {!value && <div className="skeleton" role="status" aria-busy="true"><span className="sr-only">{t.loading}</span></div>}
    {(value === 'error' || (current && !current.details)) && <section className="state-panel" role="alert">
      <h2>{t.healthError}</h2><p>{offline ? t.errorOfflineBody : t.errorBody}</p>
      <button className="button" onClick={() => setAttempt(attempt + 1)}>{t.retry}</button>
    </section>}
    {report && <section className="state-panel stack compact">
      <h2>{t.healthLast}</h2>
      <p>{slotLabels[report.dueSlot.status]} · <time dateTime={report.dueSlot.scheduledAt}>{format.timestamp(report.dueSlot.scheduledAt)} IST</time></p>
      {!!report.incidents.length && <p>{t.updateFailed}</p>}
      {current?.details && <p>{fill(t.healthMarketCount, { count: format.number(current.details.release.reportingMarkets) })}</p>}
      <ul className="stack compact" role="list">{report.feeds.map(({ source, targetDate, checkedAt, status }) =>
        <li key={source + targetDate}>{source === 'daily' ? t.dailyFeed : t.historicalFeed} · {format.shortDate(targetDate)}
          {' · '}{feedLabels[status]} · <time dateTime={checkedAt}>{format.timestamp(checkedAt)} IST</time></li>)}</ul>
    </section>}
  </article>
}

type NationalHealthResult = {
  entry: V2Entry
  details: Awaited<ReturnType<typeof import('../lib/published-v2')['loadHealth']>> | null
}
