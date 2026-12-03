import './MandiDetail.css'
import { Sep, SeparatedText } from './Sep'
import { lazy, Suspense, useEffect, useState } from 'react'
import type { CSSProperties } from 'react'
import { Bell, Info, Navigation } from 'lucide-react'
import { fill } from '../i18n/fill'
import type { District, HistoryShard, Market, Quote, ReleaseBundle } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import type { Messages } from '../i18n/en'
import { directionBand, exactHistory } from '../lib/history'
import { loadHistory } from '../lib/published'
import type { TripEstimate } from '../lib/trip'
import { DetailSheet } from './DetailSheet'
import { PanelBoundary } from './LazyPanel'

const HistoryChart = lazy(() => import('./HistoryChart'))

interface Props {
  release: ReleaseBundle
  district: District
  cropId: string
  market: Market
  quote: Quote
  estimate: TripEstimate | undefined
  origin?: string
  distance?: number | null
  distanceMethod?: string
  exampleCosts?: boolean
  feeSource: string
  currentDate: string
  language: 'en' | 'hi'
  format: Formatters
  t: Messages
  returnRoute?: string
  lotName: string
}

export function MandiDetail({ release, district, cropId, market, quote, estimate, origin, distance = estimate?.oneWayKm ?? null,
  distanceMethod, exampleCosts, feeSource, currentDate, language, format, t, returnRoute = '#/', lotName }: Props) {
  const [result, setResult] = useState<HistoryShard | 'error' | null>(null)
  const [retry, setRetry] = useState(0)
  const [windowDays, setWindowDays] = useState<7 | 30>(30)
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
  const marketState = release.catalogue.states.find(({ id }) => id === district.stateId)
  const percent = quote.max === quote.min ? 50 : (quote.modal - quote.min) * 100 / (quote.max - quote.min)
  const visibleDays = days.slice(-windowDays)
  const directions = market.gate
    ? `https://www.google.com/maps/dir/?api=1&destination=${market.gate[1]},${market.gate[0]}`
    : `https://www.google.com/maps/search/?${new URLSearchParams({
      api: '1', query: `${market.names.en} mandi ${marketDistrict?.names.en ?? market.sourceTuple[1]}`,
    })}`
  const distinctDays = new Set(days.filter(({ modal }) => modal !== null).map(({ date }) => date)).size
  const visibleCount = new Set(visibleDays.filter(({ modal }) => modal !== null).map(({ date }) => date)).size
  const quoteDate = quote.arrivalDate ?? release.manifest.arrivalDate
  const fresh = quoteDate === currentDate && !quote.carriedForward
  return <DetailSheet title={fill(t.mandiTitle, { market: market.names[language] })} onClose={() => window.location.replace(returnRoute)} t={t}
    subtitle={<>{language === 'en' && <>{market.sourceTuple[2]}<Sep /></>}
      {marketDistrict?.names[language] ?? (language === 'en' ? market.sourceTuple[1] : t.unknown)}, {marketState?.names[language] ?? market.sourceTuple[0]}</>}>
      <div className="detail-badges">
        <a className="chip" href="#/health" data-stale={!fresh}>
          {quote.carriedForward ? t.stale : fresh ? t.reportedToday : t.quoteDate}<Sep />
          <time dateTime={quoteDate}>{format.shortDate(quoteDate)}</time></a>
        <span className="chip"><span><SeparatedText text={lotName} /></span></span>
      </div>
      <section className="detail-prices">
        <h2><strong>{money(quote.modal)}</strong> <span>{t.unitQ}<Sep />{t.modal}</span></h2>
        <dl className="detail-range">
          <div><dt>{t.minimumPrice}</dt><dd>{money(quote.min)}</dd></div>
          <div><dt>{t.maximumPrice}</dt><dd>{money(quote.max)}</dd></div>
        </dl>
        <div className="price-rail" aria-hidden="true" style={{ '--modal-position': `${12 + .76 * percent}%` } as CSSProperties}><i /><b /></div>
      </section>
      <section className="detail-chart">
        <header><h2>{t.history}</h2>
          {distinctDays > 1 && <div className="chart-toggle">
            <button aria-pressed={windowDays === 30} onClick={() => setWindowDays(30)}>{t.chartThirty}</button>
            <button aria-pressed={windowDays === 7} onClick={() => setWindowDays(7)}>{t.chartSeven}</button>
          </div>}
        </header>
        {result === null ? <p role="status">{t.loading}</p> : result === 'error' ? <>
          <p role="alert">{t.historyError}</p>
          <button className="button" onClick={() => { setResult(null); setRetry(retry + 1) }}>{t.retry}</button>
        </> : visibleCount === 0 ? <p>{t.historyEmpty}</p> : <>
          {visibleCount > 1 && <p className="meta">{format.date(visibleDays[0]!.date)} – {format.date(result.throughDate)}<Sep />{t.gapLegend}</p>}
          <PanelBoundary fallback={<p role="status">{t.chartUnavailable}</p>}>
            <Suspense fallback={<div className="skeleton full" aria-hidden="true" />}>
              <HistoryChart key={windowDays} days={visibleDays} format={format} t={t} />
            </Suspense>
          </PanelBoundary>
          <details className="full">
            <summary>{t.historyTable}</summary>
            <div className="table-scroll" role="region" aria-label={t.historyTable} tabIndex={0}>
              <table>
                <thead><tr><th scope="col">{t.quoteDate}</th><th scope="col">{t.minimumPrice}{t.unitQ}</th>
                  <th scope="col">{t.modal}{t.unitQ}</th><th scope="col">{t.maximumPrice}{t.unitQ}</th></tr></thead>
                <tbody>{[...visibleDays].reverse().map((day) => <tr key={day.date}>
                  <th scope="row"><time dateTime={day.date}>{format.date(day.date)}</time></th>
                  <td>{money(day.min)}</td><td>{money(day.modal)}</td><td>{money(day.max)}</td>
                </tr>)}</tbody>
              </table>
            </div>
          </details>
        </>}
      </section>
      <section className="outlook full">
        <Info size={21} aria-hidden="true" />
        <div>
          <h2>{t.outlook}</h2>
          <p>{t[band.label]}{band.label === 'insufficientHistory' && <><Sep />{t.outlookWait}</>}</p>
          {band.changePct !== null && <p className="meta">{t.observedChange} {format.number(band.changePct)}%<Sep />{t.recentPrices}</p>}
          {days.length > 0 && <ul className="meta">{[band.prior, band.recent].map(({ from, to, count }) =>
            <li key={from}>{format.shortDate(from)}–{format.shortDate(to)}<Sep />{format.number(count)} {t.reportingDays}</li>)}</ul>}
        </div>
      </section>
      <section className="detail-breakdown">
        <h2>{t.breakdown}</h2>
        <p className="meta">{t.distance}<Sep />
          {distance === null ? t.enterDistance : <>{format.number(distance)} {t.km}
            {distanceMethod && <><Sep /><SeparatedText text={distanceMethod} /></>}</>}
        </p>
        {origin && <p className="meta"><SeparatedText text={origin} /></p>}
        {estimate ? <>
          <dl className="metrics-grid">
            <div><dt>{t.transport}{t.unitTrip}</dt><dd>{format.rupees(estimate.freightPerTrip, 0)}</dd></div>
            <div><dt>{t.transport}{t.unitQ}</dt><dd>{money(estimate.freightPerQuintal)}</dd></div>
            <div><dt>{t.fee}{t.unitQ}</dt><dd>{money(estimate.feePerQuintal)}</dd></div>
            <div><dt>{t.net}{t.unitQ}</dt><dd>{money(estimate.netPerQuintal)}</dd></div>
            <div><dt>{t.gainQ}</dt><dd>{estimate.gainPerQuintal === null ? t.gainUnavailable
              : <>{format.rupees(estimate.gainPerQuintal, 2, true)}{t.unitQ}</>}</dd></div>
          </dl>
          {exampleCosts && <p className="meta row-example-costs">{t.withExampleCosts}</p>}
          <p className="meta">{feeSource !== t.exampleFee && <>{t.feeSource}<Sep /></>}{feeSource}</p>
        </> : <p>{t.unverifiedCosts}</p>}
        <p className="meta">{t.capture}<Sep />{format.timestamp(quote.fetchedAt ?? release.manifest.fetchedAt)} IST</p>
      </section>
      <div className="detail-actions actions">
        <a className="button primary" href={directions} target="_blank" rel="noreferrer">
          <Navigation size={16} aria-hidden="true" />{market.gate ? t.directions : t.directionsSearch}
        </a>
        <a className="button soft" href="#/alerts"><Bell size={16} aria-hidden="true" />{t.setAlert}</a>
      </div>
  </DetailSheet>
}
