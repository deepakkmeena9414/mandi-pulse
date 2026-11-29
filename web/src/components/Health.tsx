import { useEffect, useRef, useState } from 'react'
import type { Catalogue, Language, Manifest, Names } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import type { Messages } from '../i18n/en'
import { loadBundle, loadCatalogue, loadHealth, readCoverage } from '../lib/published'
import type { HealthSnapshot } from '../lib/published'
import { defaultSelection } from '../lib/pilot-example'

type Props = { currentDate: string; offline: boolean; language: Language; format: Formatters; t: Messages }

function reasonLabels(t: Messages): Record<string, string> {
  return {
    exact_duplicate: t.reasonDuplicate, equivalent_quote: t.reasonEquivalent, missing_identity: t.reasonIdentity,
    wrong_arrival_date: t.reasonWrongDate, invalid_arrival_date: t.reasonDate, negative_price: t.reasonNegative,
    impossible_range: t.reasonRange, modal_below_100: t.reasonLow, invalid_price: t.reasonPrice,
    conflicting_business_key: t.reasonConflict,
  }
}

export function Health({ currentDate, offline, language, format, t }: Props) {
  const heading = useRef<HTMLHeadingElement>(null)
  const [snapshot, setSnapshot] = useState<(HealthSnapshot & { catalogue: Catalogue | null }) | 'error' | null>(null)
  const [retry, setRetry] = useState(0)
  useEffect(() => { heading.current?.focus() }, [])
  useEffect(() => {
    let active = true
    loadHealth().then(async (health) => {
      if (!active) return
      const catalogue = health.manifest ? await loadCatalogue(health.manifest).catch(() => null) : null
      if (active) setSnapshot({ ...health, catalogue })
    }, () => { if (active) setSnapshot('error') })
    return () => { active = false }
  }, [offline, retry])

  const timestamp = (value: string | null) => value ? `${format.timestamp(value)} IST` : t.unknown
  const count = (value: number | null) => value == null ? t.unknown : format.number(value)
  const report = snapshot && snapshot !== 'error' ? snapshot.report : null
  const catalogue = snapshot && snapshot !== 'error' ? snapshot.catalogue : null
  const last = report?.lastComplete
  const reasons = reasonLabels(t)
  const overdue = report && Date.now() > Date.parse(report.nextAttemptAt) + 3_600_000
  const statusLabels = { ok: t.attemptOk, failed: t.attemptFailed, partial: t.attemptPartial, empty: t.attemptEmpty }
  return <article className="stack">
    <header>
      <h1 ref={heading} tabIndex={-1}>{t.health}</h1>
      <p className="lede">{t.healthIntro}</p>
    </header>
    {snapshot === null && <p className="state-panel" role="status">{t.loading}</p>}
    {snapshot === 'error' && <section className="state-panel" role="alert">
      <h2>{t.healthError}</h2><p>{offline ? t.errorOfflineBody : t.errorBody}</p>
      <button className="button" onClick={() => { setSnapshot(null); setRetry(retry + 1) }}>{t.retry}</button>
    </section>}
    {report && snapshot && snapshot !== 'error' && <>
      {snapshot.saved && <p className="notice">{t.cachedReport} · {timestamp(new Date(snapshot.retrievedAt).toISOString())}</p>}
      <section className="state-panel">
        <h2>{t.lastAttempt}</h2>
        <p className="chip" data-stale={report.status !== 'ok'}>{statusLabels[report.status]}</p>
        {overdue && <p className="notice">{t.overdue}</p>}
        <dl className="metrics-grid">
          <div><dt>{t.attemptTime}</dt><dd>{timestamp(report.attemptedAt)}</dd></div>
          <div><dt>{t.targetDate}</dt><dd>{format.date(report.targetDate)}</dd></div>
          <div><dt>{t.sourceUpdate}</dt><dd>{timestamp(report.sourceUpdatedAt)}</dd></div>
          <div><dt>{t.nextAttempt}</dt><dd>{timestamp(report.nextAttemptAt)}</dd></div>
          <div><dt>{t.receivedRows}</dt><dd>{count(report.receivedRows)}</dd></div>
          <div><dt>{t.expectedRows}</dt><dd>{count(report.expectedRows)}</dd></div>
        </dl>
        {report.reason && <p className="meta">{t.attemptReason} · <code lang="en">{report.reason}</code></p>}
      </section>
      <section className="state-panel">
        <h2>{t.lastGood}</h2>
        {last ? <>
          <p className="chip" data-stale={last.arrivalDate < currentDate}>
            {last.arrivalDate === currentDate ? t.fresh : last.arrivalDate < currentDate ? t.stale : t.future} · {format.date(last.arrivalDate)}
          </p>
          <dl className="metrics-grid">
            <div><dt>{t.capture}</dt><dd>{timestamp(last.fetchedAt)}</dd></div>
            <div><dt>{t.sourceUpdate}</dt><dd>{timestamp(snapshot.manifest?.sourceUpdatedAt ?? null)}</dd></div>
          </dl>
          <p className="meta release-id">{t.releaseId} · {last.releaseId}</p>
          {report.quality && <dl className="metrics-grid">
            <div><dt>{t.rawRows}</dt><dd>{count(report.quality.raw)}</dd></div>
            <div><dt>{t.screenedRows}</dt><dd>{count(report.quality.screened)}</dd></div>
            <div><dt>{t.excludedRows}</dt><dd>{count(report.quality.excluded)}</dd></div>
          </dl>}
          {report.quality && <details className="full">
            <summary>{t.exclusionReasons}</summary>
            <p className="meta">{t.reasonOverlap}</p>
            <dl className="metrics-grid">{Object.entries(report.quality.reasons).map(([reason, total]) =>
              <div key={reason}><dt>{Object.hasOwn(reasons, reason) ? reasons[reason] : reason}</dt><dd>{count(total)}</dd></div>)}</dl>
            {!Object.keys(report.quality.reasons).length && <p>{t.noExclusions}</p>}
          </details>}
        </> : <p>{t.noLastGood}</p>}
        <details className="full">
          <summary>{t.missingDates} · {count(report.missingDates.length)}</summary>
          <p className="meta">{report.missingDates.map(format.date).join(' · ') || t.noGaps}</p>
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
    </>}
  </article>
}

function MarketCoverage({ manifest, catalogue, currentDate, language, t, format, offline }: Props & { manifest: Manifest; catalogue: Catalogue }) {
  const [marketStatus, setMarketStatus] = useState<{ reported: Names[]; missing: Names[]; coveredCount: number } | 'loading' | 'error' | null>(null)
  const defaultState = catalogue.districts.find(({ id }) => id === defaultSelection.districtId)?.stateId
  const [stateId, setStateId] = useState(defaultState ?? catalogue.states[0]?.id ?? '')
  const [cropId, setCropId] = useState(catalogue.crops.some(({ id }) => id === defaultSelection.cropId) ? defaultSelection.cropId : catalogue.crops[0]?.id ?? '')
  const crops = catalogue.crops.filter((crop) => crop.stateIds.includes(stateId))
  const selectedCrop = crops.some(({ id }) => id === cropId) ? cropId : crops[0]?.id ?? ''
  const nameList = (names: readonly Names[]) => names.map((label) => label[language]).join(' · ') || t.none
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
      const quoted = new Set(quoteShard.quotes.map(({ marketId }) => marketId))
      const covered = marketShard.markets.filter((market) => market.channel === 'wholesale' && market.cropIds.includes(selectedCrop))
      const reported = marketShard.markets.filter(({ id }) => quoted.has(id)).map(({ names }) => names)
      const missing = covered.filter(({ id }) => !quoted.has(id)).map(({ names }) => names)
      setMarketStatus({ reported, missing, coveredCount: covered.length })
    } catch {
      setMarketStatus('error')
    }
  }
  return <section className="state-panel full">
    <h2>{t.marketStatus}</h2>
    <p className="meta">{t.marketStatusNote} · {format.date(manifest.arrivalDate)}</p>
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
        <h3>{t.staleMandis} · {format.number(manifest.arrivalDate < currentDate ? marketStatus.reported.length : 0)}</h3>
        <p className="meta">{manifest.arrivalDate < currentDate ? nameList(marketStatus.reported) : t.none}</p>
        <h3>{t.missingMandis}{marketStatus.coveredCount > 0 && ` · ${format.number(marketStatus.missing.length)}`}</h3>
        <p className="meta">{marketStatus.coveredCount > 0 ? nameList(marketStatus.missing) : t.noVerifiedMandis}</p>
      </>}
    </div>
  </section>
}
