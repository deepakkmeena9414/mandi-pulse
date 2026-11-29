import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { CalendarDays, ChevronDown, Clock3, MapPin, Settings2, Store, Truck } from 'lucide-react'
import type { Catalogue, District, ReleaseBundle, Market, Quote } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import { districtMarkets, lotKey, lotOptions, sameLot } from '../lib/market-data'
import type { Settings, TripSettings } from '../lib/settings'
import { compareTrips } from '../lib/trip'
import type { TripEstimate } from '../lib/trip'
import type { Messages } from '../i18n/en'

import { pilotExample } from '../lib/pilot-example'

const TripEditor = lazy(() => import('./TripEditor').then(({ TripEditor }) => ({ default: TripEditor })))
const MandiDetail = lazy(() => import('./MandiDetail').then(({ MandiDetail }) => ({ default: MandiDetail })))

interface Props {
  release: ReleaseBundle
  district: District
  crop: Catalogue['crops'][number]
  settings: Settings
  saveTrip: (trip: TripSettings) => void
  saveLot: (lot: Settings['lot']) => void
  changeArea: () => void
  detailId?: string
  currentDate: string
  format: Formatters
  t: Messages
}

export function Today({ release, district, crop, settings, saveTrip, saveLot, changeArea, currentDate, format, t, detailId }: Props) {
  const { language } = settings
  const [draft, setDraft] = useState<TripSettings | null>(null)
  const [changingLot, setChangingLot] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const lotSummary = useRef<HTMLElement>(null)
  const edit = useRef<HTMLButtonElement>(null)
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => { if (!detailId) title.current?.focus() }, [detailId])

  const { arrivalDate, fetchedAt } = release.manifest
  const trip = draft ?? settings.trip
  const fresh = arrivalDate === currentDate
  const catalogueVehicles = release.catalogue.vehicles
  const districtName = district.names[language]
  const covered = districtMarkets(release, district, crop.id)
  const stateMarkets = release.markets[district.stateId]?.markets ?? []
  const localDistricts = new Set([district.id, ...district.neighbourIds])
  const localMarkets = stateMarkets.filter((market) => market.displayDistrictId !== null && localDistricts.has(market.displayDistrictId))
  const localIds = new Set(localMarkets.map(({ id }) => id))
  const quotes = release.quotes.find(({ stateId, cropId }) => stateId === district.stateId && cropId === crop.id)
    ?.quotes.filter(({ marketId }) => localIds.has(marketId)) ?? []
  const options = lotOptions(quotes)
  const savedLot = settings.lot?.cropId === crop.id && settings.lot.districtId === district.id ? settings.lot : null
  const pilotDistrict = district.id === pilotExample.districtId && crop.id === pilotExample.cropId
  const lot = savedLot ?? (pilotDistrict ? options.find((option) => sameLot(option, pilotExample.lot)) : undefined) ?? options[0]
  const selectedKey = lot ? lotKey(lot) : ''
  const lotName = lot && `${lot.variety === crop.sourceLabel ? crop.names[language] : lot.variety} · ${lot.grade === 'Grade A' ? t.gradeA : lot.grade}`
  const lotConfirmed = savedLot?.confirmed === true
  const illustrative = pilotDistrict && !covered.length && Boolean(lot && sameLot(lot, pilotExample.lot))
  const exampleRoutes = illustrative ? Object.entries(pilotExample.routes).map(([marketId, oneWayKm]) =>
    ({ marketId, oneWayKm, method: 'estimated' as const, asOf: null })) : []
  const markets = illustrative
    ? localMarkets.filter(({ id }) => Object.hasOwn(pilotExample.routes, id)).map((market) => ({
      ...market, feePct: market.feePct ?? pilotExample.feePct,
    }))
    : covered
  const vehicles = illustrative ? catalogueVehicles.map((vehicle) => vehicle.id === pilotExample.vehicleId
    ? { ...vehicle, ratePerVehicleKm: vehicle.ratePerVehicleKm ?? pilotExample.ratePerVehicleKm } : vehicle) : catalogueVehicles
  const vehicle = vehicles.find(({ id }) => id === trip.vehicleId)
    ?? vehicles.find(({ id }) => illustrative && id === pilotExample.vehicleId) ?? vehicles[0]
  const rate = vehicle ? trip.rates[vehicle.id] ?? vehicle.ratePerVehicleKm : null
  const overrides = trip.overridesByDistrict[district.id] ?? {}
  const publishedRoutes = release.routes[district.id]?.routes ?? []
  const exampleDefaults = exampleRoutes.filter(({ marketId }) => !publishedRoutes.some((route) => route.marketId === marketId))
  const routes = [...publishedRoutes, ...exampleDefaults]
  const exampleDistanceIds = new Set(exampleDefaults.map(({ marketId }) => marketId))
  const matching = lot ? quotes.filter((quote) => sameLot(lot, quote)) : []
  const lookup = new Map(matching.map((quote) => [quote.marketId, quote]))
  const candidates = markets.map((market) => ({
    mandiId: market.id,
    oneWayKm: overrides[market.id]?.oneWayKm ?? routes.find(({ marketId }) => marketId === market.id)?.oneWayKm ?? null,
    feePct: overrides[market.id]?.feePct ?? market.feePct,
    modalPerQuintal: lookup.get(market.id)?.modal ?? null,
  }))
  const result = compareTrips(candidates, { ...trip, ratePerVehicleKm: rate }, { fresh, lotConfirmed: lotConfirmed && !illustrative })
  const assumed = !lotConfirmed && !illustrative
  const leading = result.ranked[0]
  const answer = result.best ?? ((assumed || illustrative) && fresh && result.ranked.length >= 2
    && leading?.gainPerQuintal != null && leading.gainPerTrip != null
    ? { ...leading, gainPerQuintal: leading.gainPerQuintal, gainPerTrip: leading.gainPerTrip } : null)
  const answerMarket = markets.find(({ id }) => id === answer?.mandiId)
  const baseline = markets.find(({ id }) => id === result.baselineId)
  const baselineRoute = routes.find(({ marketId }) => marketId === baseline?.id)
  const baselineOverride = baseline ? overrides[baseline.id]?.oneWayKm : undefined
  const baselineDistance = baselineOverride ?? baselineRoute?.oneWayKm
  const baselineMethod = baselineOverride !== undefined ? t.manual : baseline && exampleDistanceIds.has(baseline.id) ? t.exampleDistance : baselineRoute ? t[baselineRoute.method] : t.unknown
  const freshness = fresh ? t.freshQuotes : arrivalDate < currentDate ? t.stale : t.future
  const status = !fresh ? arrivalDate > currentDate ? t.futureNote : t.historicalNote
    : result.baselineStatus === 'missing-quote' ? t.missingBaselineQuote
    : result.baselineStatus === 'missing-costs' ? t.missingBaselineCosts
    : result.baselineStatus === 'unknown-distance' ? t.unknownBaseline
    : matching.length === 1 ? t.singleQuote
    : result.ranked.length < 2 ? t.comparisonUnavailable
    : t.comparisonUnavailable
  const previewEstimate = leading
  const previewName = markets.find(({ id }) => id === previewEstimate?.mandiId)?.names[language]
  const preview = previewEstimate && previewName
    ? `${previewName} · ${format.rupees(previewEstimate.netPerQuintal, 2)}${t.unitQ} · ${previewEstimate.gainPerTrip == null
      ? t.gainUnavailable : `${format.rupees(previewEstimate.gainPerTrip, 0, true)}${t.unitTrip}`}`
    : t.previewUnavailable

  function closeEditor(save: boolean) {
    if (save && draft) {
      saveTrip(draft)
      setAnnouncement(`${t.updated} ${preview}`)
    }
    setDraft(null)
    requestAnimationFrame(() => edit.current?.focus())
  }

  function dateChip() {
    const Icon = fresh ? CalendarDays : Clock3
    return (
      <a className="chip date-link" href="#/health" data-stale={!fresh}>
        <Icon size={15} aria-hidden="true" />
        {freshness} · <time dateTime={arrivalDate}>{format.shortDate(arrivalDate)}</time>
      </a>
    )
  }

  function row(market: Market, quote: Quote, estimate?: TripEstimate, rank?: number) {
    const route = routes.find(({ marketId }) => marketId === market.id)
    const manual = overrides[market.id]?.oneWayKm
    const distance = manual ?? route?.oneWayKm
    const method = manual !== undefined ? t.manual : exampleDistanceIds.has(market.id) ? t.exampleDistance : route ? t[route.method] : t.unknown
    return (
      <li className="market-row" key={market.id}>
        <div className="market-heading">
          {rank !== undefined && <span className="rank">{format.number(rank)}</span>}
          <div>
            <h3>{market.names[language]}</h3>
            <p className="meta">{distance == null ? t.unknown : `${format.number(distance)} ${t.km} · ${method}`}</p>
          </div>
          {!estimate && <strong className="amount gross">{format.rupees(quote.modal, 2)}<small>{t.unitQ}</small></strong>}
        </div>
        {estimate && <dl className="row-metrics">
          <div><dt>{t.net}</dt><dd>{format.rupees(estimate.netPerQuintal, 2)}<small>{t.unitQ}</small></dd></div>
          <div><dt>{t.gain}</dt><dd>{estimate.gainPerTrip == null ? t.unknown : format.rupees(estimate.gainPerTrip, 0, true)}{estimate.gainPerTrip != null && <small>{t.unitTrip}</small>}</dd></div>
          <div><dt>{t.transport}</dt><dd>{format.rupees(estimate.freightPerQuintal, 2)}<small>{t.unitQ}</small></dd></div>
          <div><dt>{t.gainQ}</dt><dd>{estimate.gainPerQuintal == null ? t.unknown : `${format.rupees(estimate.gainPerQuintal, 2, true)}${t.unitQ}`}</dd></div>
        </dl>}
        <div className="row-footer">
          <span className="meta" lang="en">{quote.variety} · {quote.grade}</span>
          <a className="button" href={`#/mandi/${market.id}`}>{t.mandiDetail}<span className="sr-only"> · {market.names[language]}</span></a>
        </div>
        <details className="breakdown">
          <summary>{t.breakdown}<ChevronDown size={16} aria-hidden="true" /></summary>
          <dl className="row-metrics">
            <div><dt>{t.modal}</dt><dd>{format.rupees(quote.modal, 2)}<small>{t.unitQ}</small></dd></div>
            <div><dt>{t.priceRange}</dt><dd>{format.rupees(quote.min, 2)}–{format.rupees(quote.max, 2)}<small>{t.unitQ}</small></dd></div>
            {estimate && <>
              <div><dt>{t.fee}</dt><dd>{format.rupees(estimate.feePerQuintal, 2)}<small>{t.unitQ}</small></dd></div>
              <div><dt>{t.netTrip}</dt><dd>{format.rupees(estimate.netPerTrip, 0)}</dd></div>
            </>}
          </dl>
          <p className="meta">{manual !== undefined ? t.manual : distance == null ? t.unknown : `${illustrative ? t.exampleOrigin : t.origin} · ${districtName}`}</p>
        </details>
      </li>
    )
  }

  if (detailId) {
    const market = localMarkets.find(({ id }) => id === detailId)
    const quote = lookup.get(detailId)
    const estimate = result.ranked.find(({ mandiId }) => mandiId === detailId)
    if (!market || !quote) return <section className="state-panel"><h1>{t.noQuotes}</h1>
      <a href="#/" className="button">{t.backToToday}</a></section>
    const origin = overrides[detailId]?.oneWayKm !== undefined ? t.manual : `${illustrative ? t.exampleOrigin : t.origin} · ${districtName}`
    return <Suspense fallback={<p role="status">{t.loading}</p>}><MandiDetail key={`${release.manifest.releaseId}/${detailId}/${selectedKey}`} {...{
      release, district, cropId: crop.id, market, quote, estimate, origin, currentDate, language, format, t,
      feeSource: overrides[detailId]?.feePct !== undefined ? t.overrideFee : market.feeSource ?? (illustrative ? t.exampleFee : t.unknown),
    }} /></Suspense>
  }

  function confirmLot() {
    if (!lot) return
    saveLot({ ...lot, cropId: crop.id, districtId: district.id, confirmed: true })
    setAnnouncement(t.lotConfirmed)
    setChangingLot(false)
    requestAnimationFrame(() => lotSummary.current?.focus())
  }

  const lotPanel = lot && (
    <details id="lot-options" className="lot-panel" open={changingLot} onToggle={(event) => setChangingLot(event.currentTarget.open)}>
      <summary ref={lotSummary}><span>{t.chooseLot}: {lotName}</span>
        <span className="lot-change">{t.changeLot}<ChevronDown size={16} aria-hidden="true" /></span></summary>
      <div className="lot-edit stack compact">
        {(options.length > 1 || (options.length > 0 && !matching.length)) && <label className="lot-picker">
          <span className="meta">{t.lotVariety} / {t.lotGrade}</span>
          <select value={selectedKey} onChange={({ target }) => {
            const selection = options.find((option) => lotKey(option) === target.value)
            if (selection) saveLot({ ...selection, cropId: crop.id, districtId: district.id, confirmed: false })
          }}>
            {!matching.length && <option value={selectedKey} disabled>{lot.variety} · {lot.grade}</option>}
            {options.map((option) => <option lang="en" key={lotKey(option)} value={lotKey(option)}>{option.variety} · {option.grade}</option>)}
          </select>
        </label>}
        <p className="meta">{t.lotNote}</p>
        {matching.length > 0 && (lotConfirmed ? <p className="meta">{t.lotConfirmed}</p> : <button className="button" onClick={confirmLot}>{t.confirmLot}</button>)}
      </div>
    </details>
  )

  return (
    <article className="today stack">
      <header className="today-header">
        <div>
          <p className="eyebrow"><MapPin size={15} aria-hidden="true" />{districtName}</p>
          <h1 ref={title} tabIndex={-1}>{t.today} <span className="title-dot">/</span> {crop.names[language]}</h1>
        </div>
        <button className="button" onClick={changeArea}>{t.changeArea}</button>
      </header>
      <div className="context-strip">
        {dateChip()}
      </div>
      {matching.length === 0 ? (
        <>
          <section className="state-panel">
            <Store size={28} aria-hidden="true" /><h2>{t.noQuotes}</h2><p>{t.noQuotesBody}</p>
          </section>
          {lotPanel}
        </>
      ) : <>
        <section className="hero" data-winner={Boolean(answerMarket && result.best)}>
          {answerMarket && answer ? <>
            <p className="eyebrow"><Store size={17} aria-hidden="true" />{illustrative ? t.exampleEstimate : assumed ? t.net : t.best}</p>
            <div className="hero-answer">
              <h2>{illustrative && <span className="answer-prefix">{t.sellAt} </span>}{answerMarket.names[language]}</h2>
              <p className="answer-gain amount">{format.rupees(answer.gainPerTrip, 0, true)} <span>{t.thisTrip}</span></p>
            </div>
            <p className="hero-price amount">{format.rupees(answer.netPerQuintal, 2)}<small>{t.unitQ}</small></p>
            <p className="meta">{t.net} · {format.rupees(answer.netPerTrip, 0)}{t.unitTrip}</p>
            <dl className="hero-gains">
              <div><dt>{t.gainQ}</dt><dd>{format.rupees(answer.gainPerQuintal, 2, true)}<small>{t.unitQ}</small></dd></div>
            </dl>
            {lotConfirmed && !illustrative && <p className="meta">{result.exceedsMinimumGain ? t.aboveMinimum : t.belowMinimum} {format.rupees(trip.minimumGainPerTrip, 0)}{t.unitTrip}</p>}
          </> : <>
            <p className="eyebrow"><Store size={17} aria-hidden="true" />{arrivalDate > currentDate ? t.future : !fresh ? t.historical : t.comparison}</p>
            <p>{result.ranked.length === 0 ? markets.length ? t.missingCosts : t.noCoveredMandis : status}</p>
          </>}
          {assumed && lot && <div className="assumed-lot">
            <p className="meta">{t.assumedLot} {lotName}</p>
            <button className="button" onClick={confirmLot}>{t.confirmAssumedLot}</button>
            <a className="button" href="#lot-options" onClick={(event) => {
              event.preventDefault()
              setChangingLot(true)
              lotSummary.current?.focus()
            }}>{t.changeLot}</a>
          </div>}
          {baseline && <p className="baseline"><span>{illustrative ? t.exampleBaseline : t.baseline}</span> <strong>{baseline.names[language]}{baselineDistance != null && ` · ${format.number(baselineDistance)} ${t.km} · ${baselineMethod}`}</strong></p>}
          <div className="hero-footer">
            <div>
              <p className="meta"><Truck size={16} aria-hidden="true" />{format.number(trip.loadQuintals)} {t.quintals}
                {vehicle && ` · ${vehicle.names[language]}`}
                {rate != null && ` · ${format.number(rate)} ${t.rateUnit}`}</p>
              {baselineDistance != null && <p className="meta">{baselineOverride !== undefined ? t.manual : `${illustrative ? t.exampleOrigin : t.origin} · ${districtName}`}</p>}
            </div>
            {markets.length > 0 && <button ref={edit} className="button" onClick={() => setDraft({ ...settings.trip, vehicleId: vehicle?.id ?? '' })}>
              <Settings2 size={17} aria-hidden="true" />{t.edit}
            </button>}
          </div>
          {illustrative && <p className="meta">{t.exampleCaution}</p>}
        </section>
        {lotPanel}
        {result.ranked.length > 0 && <section className="ranking stack compact">
          <h2>{matching.length === 1 ? t.reported : t.rankings}</h2>
          <p className="meta">{matching.length === 1 ? t.singleQuote : t.rankedIntro}</p>
          <ol className="rank-list" role="list">{result.ranked.slice(0, 5).map((estimate, index) => {
            const market = markets.find(({ id }) => id === estimate.mandiId)
            const quote = lookup.get(estimate.mandiId)
            return market && quote ? row(market, quote, estimate, matching.length > 1 ? index + 1 : undefined) : null
          })}</ol>
        </section>}
        {matching.some(({ marketId }) => !result.ranked.some(({ mandiId }) => mandiId === marketId)) &&
          <section className="ranking stack compact">
            <h2>{t.reported}</h2><p className="meta">{t.missingCosts}</p>
            <ul className="rank-list" role="list">{matching.map((quote) => {
              if (result.ranked.some(({ mandiId }) => mandiId === quote.marketId)) return null
              const market = localMarkets.find(({ id }) => id === quote.marketId)
              return market ? row(market, quote) : null
            })}</ul>
          </section>}
      </>}
      <footer className="data-note meta">
        <p>{t.capture} · <time dateTime={fetchedAt}>{format.timestamp(fetchedAt)} IST</time></p>
        <p>{t.unitExplained}</p>
      </footer>
      <p className="sr-only" aria-live="polite">{announcement}</p>
      {draft && <Suspense fallback={<p role="status">{t.loadingTrip}</p>}><TripEditor trip={draft} districtId={district.id} vehicles={vehicles} markets={markets} routes={routes} exampleDistanceIds={exampleDistanceIds}
        language={language} t={t} format={format} preview={preview} change={setDraft} close={closeEditor} /></Suspense>}
    </article>
  )
}
