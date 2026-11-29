import { Sep, SeparatedText } from './Sep'
import { Component, lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import { Bell, Info, Navigation, X } from 'lucide-react'
import { fill } from '../i18n/fill'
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
  returnRoute?: string
  lotName?: string
}

export function DetailSheet({ title, subtitle, returnRoute, t, children }: {
  title: string; subtitle?: ReactNode; returnRoute: string; t: Messages; children: ReactNode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    const sheet = dialog.current
    if (!sheet) return
    const previous = document.activeElement
    if (sheet.showModal) sheet.showModal()
    else sheet.open = true
    heading.current?.focus({ preventScroll: true })
    return () => {
      if (sheet.close) sheet.close()
      else sheet.open = false
      const restoreFocus = previous instanceof HTMLElement && previous !== document.body && previous.isConnected
        ? previous : document.querySelector<HTMLElement>('#content h1')
      restoreFocus?.focus({ preventScroll: true })
    }
  }, [])
  const dismiss = () => window.location.replace(returnRoute)
  return <dialog ref={dialog} className="detail-sheet" aria-labelledby="detail-title"
    onCancel={(event) => { event.preventDefault(); dismiss() }}
    onClick={(event) => {
      if (event.target !== event.currentTarget) return
      const rect = event.currentTarget.getBoundingClientRect()
      if (event.clientY < rect.top || event.clientX < rect.left || event.clientX > rect.right) dismiss()
    }}>
    <article className="detail-content">
      <div className="sheet-grab" aria-hidden="true" />
      <header className="detail-heading">
        <button className="icon-button detail-close" onClick={dismiss} aria-label={t.close}><X size={21} aria-hidden="true" /></button>
        <h1 ref={heading} tabIndex={-1} id="detail-title">{title}</h1>
        {subtitle && <p className="meta">{subtitle}</p>}
      </header>
      {children}
    </article>
  </dialog>
}

export function MandiDetail({ release, district, cropId, market, quote, estimate, origin, feeSource, currentDate, language, format, t, returnRoute = '#/', lotName }: Props) {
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
  const directions = market.gate && `https://www.google.com/maps/dir/?api=1&destination=${market.gate[1]},${market.gate[0]}`
  return <DetailSheet title={fill(t.mandiTitle, { market: market.names[language] })} returnRoute={returnRoute} t={t}
    subtitle={<><span lang="en">{market.sourceTuple[2]}</span><Sep />{marketDistrict?.names[language] ?? market.sourceTuple[1]}, {marketState?.names[language] ?? market.sourceTuple[0]}</>}>
      <div className="detail-badges">
        <a className="chip" href="#/health" data-stale={release.manifest.arrivalDate !== currentDate}>
          {release.manifest.arrivalDate === currentDate ? t.reportedToday : t.quoteDate}<Sep />
          <time dateTime={release.manifest.arrivalDate}>{format.shortDate(release.manifest.arrivalDate)}</time></a>
        <span className="chip"><span><SeparatedText text={lotName ?? `${quote.variety} · ${quote.grade}`} /></span></span>
        {estimate && <span className="chip">{format.number(estimate.oneWayKm)} {t.km}</span>}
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
          {days.length > 0 && <div className="chart-toggle">
            <button aria-pressed={windowDays === 30} onClick={() => setWindowDays(30)}>{t.chartThirty}</button>
            <button aria-pressed={windowDays === 7} onClick={() => setWindowDays(7)}>{t.chartSeven}</button>
          </div>}
        </header>
        {result === null ? <p role="status">{t.loading}</p> : result === 'error' ? <>
          <p role="alert">{t.historyError}</p>
          <button className="button" onClick={() => { setResult(null); setRetry(retry + 1) }}>{t.retry}</button>
        </> : days.length === 0 ? <p>{t.historyEmpty}</p> : <>
          <p className="meta">{format.date(visibleDays[0]!.date)} – {format.date(result.throughDate)}<Sep />{t.gapLegend}</p>
          <ChartBoundary fallback={<p role="status">{t.chartUnavailable}</p>}>
            <Suspense fallback={<div className="skeleton full" aria-hidden="true" />}>
              <HistoryChart key={windowDays} days={visibleDays} format={format} t={t} />
            </Suspense>
          </ChartBoundary>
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
      <div className="detail-actions actions">
        {directions
          ? <a className="button primary" href={directions} target="_blank" rel="noreferrer"><Navigation size={16} aria-hidden="true" />{t.directions}</a>
          : <button className="button" disabled aria-describedby="directions-note"><Navigation size={16} aria-hidden="true" />{t.directions}</button>}
        <a className="button soft" href="#/alerts"><Bell size={16} aria-hidden="true" />{t.setAlert}</a>
      </div>
      {!directions && <p id="directions-note" className="meta">{t.directionsUnavailable}</p>}
      <section className="detail-breakdown">
        <h2>{t.breakdown}</h2>
        {estimate ? <>
          <dl className="metrics-grid">
            <div><dt>{t.distance}</dt><dd>{format.number(estimate.oneWayKm)} {t.km}</dd></div>
            <div><dt>{t.transport}{t.unitTrip}</dt><dd>{format.rupees(estimate.freightPerTrip, 0)}</dd></div>
            <div><dt>{t.fee}{t.unitQ}</dt><dd>{money(estimate.feePerQuintal)}</dd></div>
            <div><dt>{t.net}{t.unitQ}</dt><dd>{money(estimate.netPerQuintal)}</dd></div>
          </dl>
          <p className="meta"><SeparatedText text={origin} /></p>
          <p className="meta">{t.feeSource}<Sep />{feeSource}</p>
        </> : <p>{t.unverifiedCosts}</p>}
        <p className="meta">{t.capture}<Sep />{format.timestamp(release.manifest.fetchedAt)} IST</p>
      </section>
  </DetailSheet>
}
