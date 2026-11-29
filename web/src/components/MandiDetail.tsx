import { Component, lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { District, HistoryShard, Market, Quote, ReleaseBundle } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import type { Messages } from '../i18n/en'
import { directionBand, exactHistory } from '../lib/history'
import { loadHistory } from '../lib/published'
import type { TripEstimate } from '../lib/trip'

const HistoryChart = lazy(() => import('./HistoryChart'))

class ChartBoundary extends Component<{ fallback: ReactNode; children: ReactNode }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}

interface Props {
  release: ReleaseBundle
  district: District
  cropId: string
  market: Market
  quote: Quote
  estimate: TripEstimate | undefined
  origin: string
  feeSource: string
  currentDate: string
  language: 'en' | 'hi'
  format: Formatters
  t: Messages
}

export function MandiDetail({ release, district, cropId, market, quote, estimate, origin, feeSource, currentDate, language, format, t }: Props) {
  const [result, setResult] = useState<HistoryShard | 'error' | null>(null)
  const [retry, setRetry] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => { heading.current?.focus() }, [])
  useEffect(() => {
    let active = true
    loadHistory(release.manifest, district.stateId, cropId, market.id).then(
      (history) => { if (active) setResult(history) },
      () => { if (active) setResult('error') },
    )
    return () => { active = false }
  }, [release.manifest, district.stateId, cropId, market.id, retry])
  const days = result && result !== 'error' ? exactHistory(result, quote) : []
  const band = directionBand(days, currentDate, release.rules)
  const money = (value: number | null) => value === null ? '—' : format.rupees(value)
  const marketDistrict = release.catalogue.districts.find(({ id }) => id === market.displayDistrictId)
  return <article className="stack">
    <nav><a className="button" href="#/">{t.backToToday}</a></nav>
    <header>
      <p className="eyebrow">{marketDistrict?.names[language] ?? market.sourceTuple[1]}</p>
      <h1 ref={heading} tabIndex={-1}>{market.names[language]}</h1>
      <p className="meta" lang="en">{market.sourceTuple[2]} · {quote.variety} · {quote.grade}</p>
    </header>
    <section className="state-panel">
      <h2>{t.quoteDate} · {format.date(release.manifest.arrivalDate)}</h2>
      <dl className="metrics-grid">
        <div><dt>{t.minimumPrice}{t.unitQ}</dt><dd>{money(quote.min)}</dd></div>
        <div><dt>{t.modal}{t.unitQ}</dt><dd>{money(quote.modal)}</dd></div>
        <div><dt>{t.maximumPrice}{t.unitQ}</dt><dd>{money(quote.max)}</dd></div>
      </dl>
      <p className="meta">{t.capture} · {format.timestamp(release.manifest.fetchedAt)} IST</p>
    </section>
    <section className="state-panel">
      <h2>{t.history}</h2>
      {result === null ? <p role="status">{t.loading}</p> : result === 'error' ? <>
        <p role="alert">{t.historyError}</p>
        <button className="button" onClick={() => { setResult(null); setRetry(retry + 1) }}>{t.retry}</button>
      </> : days.length === 0 ? <p>{t.historyEmpty}</p> : <>
        <p className="meta">{format.date(days[0]!.date)} – {format.date(result.throughDate)} · {t.gapLegend}</p>
        <ChartBoundary fallback={<p role="status">{t.chartUnavailable}</p>}>
          <Suspense fallback={<div className="skeleton full" aria-hidden="true" />}>
            <HistoryChart days={days} format={format} t={t} />
          </Suspense>
        </ChartBoundary>
        <details className="full">
          <summary>{t.historyTable}</summary>
          <div className="table-scroll" role="region" aria-label={t.historyTable} tabIndex={0}>
            <table>
              <thead><tr><th scope="col">{t.quoteDate}</th><th scope="col">{t.minimumPrice}{t.unitQ}</th>
                <th scope="col">{t.modal}{t.unitQ}</th><th scope="col">{t.maximumPrice}{t.unitQ}</th></tr></thead>
              <tbody>{[...days].reverse().map((day) => <tr key={day.date}>
                <th scope="row"><time dateTime={day.date}>{format.date(day.date)}</time></th>
                <td>{money(day.min)}</td><td>{money(day.modal)}</td><td>{money(day.max)}</td>
              </tr>)}</tbody>
            </table>
          </div>
        </details>
      </>}
      <div className="outlook full">
        <h3>{t.outlook}</h3>
        <p>{t[band.label]}</p>
        {band.changePct !== null && <p className="meta">{t.observedChange} {format.number(band.changePct)}% · {t.recentPrices}</p>}
        {days.length > 0 && <ul className="meta">{[band.prior, band.recent].map(({ from, to, count }) =>
          <li key={from}>{format.shortDate(from)}–{format.shortDate(to)} · {format.number(count)} {t.reportingDays}</li>)}</ul>}
      </div>
    </section>
    <section className="state-panel">
      <h2>{t.breakdown}</h2>
      {estimate ? <>
        <dl className="metrics-grid">
          <div><dt>{t.distance}</dt><dd>{format.number(estimate.oneWayKm)} {t.km}</dd></div>
          <div><dt>{t.transport}{t.unitTrip}</dt><dd>{format.rupees(estimate.freightPerTrip, 0)}</dd></div>
          <div><dt>{t.fee}{t.unitQ}</dt><dd>{money(estimate.feePerQuintal)}</dd></div>
          <div><dt>{t.net}{t.unitQ}</dt><dd>{money(estimate.netPerQuintal)}</dd></div>
        </dl>
        <p className="meta">{origin}</p>
        <p className="meta">{t.feeSource} · {feeSource}</p>
      </> : <p>{t.unverifiedCosts}</p>}
    </section>
  </article>
}
