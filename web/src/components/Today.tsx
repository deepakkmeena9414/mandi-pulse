import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import { CalendarDays, Check, ChevronDown, Clock3, Leaf, MapPin, Scale, Store, Truck } from 'lucide-react'
import type { Catalogue, District, ReleaseBundle, Market, Quote } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import { districtMarkets, lotKey, lotOptions, sameLot } from '../lib/market-data'
import type { Settings, TripSettings } from '../lib/settings'
import { compareTrips } from '../lib/trip'
import type { TripEstimate } from '../lib/trip'
import type { Messages } from '../i18n/en'

import { shiftDate } from '../lib/calendar'
import { pilotExample } from '../lib/pilot-example'
import { fill } from '../i18n/fill'
import { CountUp } from './CountUp'
import { Sep, SeparatedText } from './Sep'
import { Receipt } from './Receipt'
import type { AlertPreview } from './Alerts'
import type { MapMarket } from './MarketMap'

const TripEditor = lazy(() => import('./TripEditor').then(({ TripEditor }) => ({ default: TripEditor })))
const MandiDetail = lazy(() => import('./MandiDetail').then(({ MandiDetail }) => ({ default: MandiDetail })))
const DetailSheet = lazy(() => import('./MandiDetail').then(({ DetailSheet }) => ({ default: DetailSheet })))

const MarketMap = lazy(() => import('./MarketMap').then(({ MarketMap }) => ({ default: MarketMap })))
const Alerts = lazy(() => import('./Alerts').then(({ Alerts }) => ({ default: Alerts })))
const Sparkline = lazy(() => import('./Sparkline'))

interface Props {
  release: ReleaseBundle
  district: District
  crop: Catalogue['crops'][number]
  settings: Settings
  saveTrip: (trip: TripSettings) => void
  saveLot: (lot: Settings['lot']) => void
  changeArea: () => void
  detailId?: string
  view: 'today' | 'map' | 'alerts'
  changeAlert: (trip: TripSettings, alertWhenPays: boolean) => void
  changeLanguage: () => void
  currentDate: string
  now: number
  format: Formatters
  t: Messages
}

export function Today({ release, district, crop, settings, saveTrip, saveLot, changeArea, currentDate, now, format, t, detailId, view, changeAlert, changeLanguage }: Props) {
  const { language } = settings
  const [draft, setDraft] = useState<TripSettings | null>(null)
  const [changingLot, setChangingLot] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const [sparksNear, setSparksNear] = useState(false)
  const rankingRef = useRef<HTMLElement>(null)
  const lotSummary = useRef<HTMLElement>(null)
  const edit = useRef<HTMLButtonElement | null>(null)
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => { if (view === 'today') title.current?.focus({ preventScroll: true }) }, [view])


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
  const varietyName = lot?.variety === crop.sourceLabel ? crop.names[language] : lot?.variety
  const gradeName = lot?.grade === 'Grade A' ? t.gradeA : lot?.grade
  const lotName = lot && `${varietyName} · ${gradeName}`
  const lotLabel = lot && <>{varietyName}<Sep /><span className="lot-grade">{gradeName}</span></>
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
  useEffect(() => {
    if (!rankingRef.current || sparksNear) return
    if (typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(([entry]) => {
      if (entry?.isIntersecting) {
        setSparksNear(true)
        observer.disconnect()
      }
    }, { rootMargin: '0px 0px 100px' })
    observer.observe(rankingRef.current)
    return () => observer.disconnect()
  }, [view, sparksNear, release.manifest.releaseId, result.ranked.length])
  const assumed = !lotConfirmed
  const leading = result.ranked[0]
  const answer = result.ranked.length >= 2 && leading?.gainPerTrip != null
    ? { ...leading, gainPerTrip: leading.gainPerTrip } : null
  const answerMarket = markets.find(({ id }) => id === answer?.mandiId)
  const answerRoute = routes.find(({ marketId }) => marketId === answer?.mandiId)
  const farmerDistance = answer && overrides[answer.mandiId]?.oneWayKm !== undefined
  const travelMinutes = answer ? answer.oneWayKm * 60 / 36 : 0
  const baseline = markets.find(({ id }) => id === result.baselineId)
  const best = result.best
  const verified = best && lot && release.rules.validatedRoutes.find((entry) =>
    entry.districtId === district.id && entry.baselineId === baseline?.id && entry.marketId === best.mandiId
    && entry.cropId === crop.id && sameLot(entry, lot) && entry.validatedOn <= currentDate && entry.validThrough >= currentDate
   )
  const missesArrivalWindow = verified && now + travelMinutes * 60_000
    > Date.parse(`${currentDate}T${verified.latestArrivalIST}:00+05:30`)
  const answerDistrict = release.catalogue.districts.find(({ id }) => id === answerMarket?.displayDistrictId)
  const leadingMarket = markets.find(({ id }) => id === leading?.mandiId)
  const baselineEstimate = result.ranked.find(({ mandiId }) => mandiId === baseline?.id)
  const baselineRoute = routes.find(({ marketId }) => marketId === baseline?.id)
  const baselineOverride = baseline ? overrides[baseline.id]?.oneWayKm : undefined
  const baselineDistance = baselineOverride ?? baselineRoute?.oneWayKm
  const baselineMethod = baselineOverride !== undefined ? t.manual : baseline && exampleDistanceIds.has(baseline.id) ? t.exampleDistance : baselineRoute ? t[baselineRoute.method] : t.unknown
  const freshness = fresh ? t.freshQuotes : arrivalDate < currentDate ? t.stale : t.future
  const stale = arrivalDate < currentDate
  const staleTag = arrivalDate === shiftDate(currentDate, -1) ? t.yesterdayPrice : t.stale
  const status = result.baselineStatus === 'missing-quote' ? t.missingBaselineQuote
    : result.baselineStatus === 'missing-costs' ? t.missingBaselineCosts
    : result.baselineStatus === 'unknown-distance' ? t.unknownBaseline
    : matching.length === 1 ? t.singleQuote
    : t.comparisonUnavailable
  const load = `${format.number(trip.loadQuintals)} ${t.quintals}`
  const previewEstimate = leading
  const previewName = markets.find(({ id }) => id === previewEstimate?.mandiId)?.names[language]
  const preview = previewEstimate && previewName
    ? `${previewName} · ${format.rupees(previewEstimate.netPerQuintal, 2)}${t.unitQ} · ${previewEstimate.gainPerTrip == null
      ? t.gainUnavailable : `${format.rupees(previewEstimate.gainPerTrip, 0, true)}${t.unitTrip}`}`
    : t.previewUnavailable

  function openEditor(event: MouseEvent<HTMLButtonElement>) {
    edit.current = event.currentTarget
    setDraft({ ...settings.trip, vehicleId: vehicle?.id ?? '' })
  }

  function closeEditor(save: boolean) {
    if (save && draft) {
      saveTrip(draft)
      setAnnouncement(`${t.updated} ${preview.replaceAll(" · ", ", ")}`)
    }
    setDraft(null)
    requestAnimationFrame(() => edit.current?.focus())
  }

  function dateChip() {
    const Icon = fresh ? CalendarDays : Clock3
    return (
      <a className="chip date-link" href="#/health" data-stale={!fresh}>
        <Icon size={15} aria-hidden="true" />
        <span>{freshness}<Sep /><time dateTime={arrivalDate}>{format.shortDate(arrivalDate)}</time></span>
      </a>
    )
  }

  function row(market: Market, quote: Quote, estimate?: TripEstimate, rank?: number) {
    const route = routes.find(({ marketId }) => marketId === market.id)
    const manual = overrides[market.id]?.oneWayKm
    const distance = manual ?? route?.oneWayKm
    const method = manual !== undefined ? t.manual : exampleDistanceIds.has(market.id) ? t.exampleDistance : route ? t[route.method] : t.unknown
    const winner = estimate && best?.mandiId === market.id
    const name = market.names[language]
    return (
      <li className="market-row" key={market.id} data-winner={Boolean(winner)}>
        <a className="market-heading" href={`#/mandi/${market.id}${view === 'map' ? '?from=map' : ''}`}>
          {rank !== undefined && <span className="rank">{winner ? <><span aria-hidden="true">★</span><span className="sr-only">{format.number(rank)}</span></> : format.number(rank)}</span>}
          <div className="market-name">
            <h3>{name}</h3>
            <p className="meta">{distance == null ? t.unknown : <>{format.number(distance)} {t.km}<Sep />{method}</>}</p>
          </div>
          {estimate && sparksNear && <Suspense fallback={null}><Sparkline
            key={`${release.manifest.releaseId}/${market.id}/${selectedKey}`} manifest={release.manifest}
            stateId={district.stateId} cropId={crop.id} quote={quote} /></Suspense>}
          <div className="market-amount">
            <strong className="amount">{format.rupees(estimate?.netPerQuintal ?? quote.modal, 2)}<small>{t.unitQ}</small></strong>
            {estimate && <span className="meta">
              {market.id === baseline?.id ? t.baselineShort : estimate.gainPerTrip == null ? t.gainUnavailable
                : `${format.rupees(estimate.gainPerTrip, 0, true)}${t.unitTrip}`}
            </span>}
          </div>
        </a>
        <details className="breakdown">
          <summary aria-label={`${t.breakdown}, ${name}`}>{t.breakdown}<ChevronDown size={16} aria-hidden="true" /></summary>
          <dl className="row-metrics">
            <div><dt>{t.modal}</dt><dd>{format.rupees(quote.modal, 2)}{t.unitQ}</dd></div>
            <div><dt>{t.priceRange}</dt><dd>{format.rupees(quote.min, 2)}–{format.rupees(quote.max, 2)}{t.unitQ}</dd></div>
            {estimate && <>
              <div><dt>{t.transport}</dt><dd>{format.rupees(estimate.freightPerQuintal, 2)}{t.unitQ}</dd></div>
              <div><dt>{t.fee}</dt><dd>{format.rupees(estimate.feePerQuintal, 2)}{t.unitQ}</dd></div>
              <div><dt>{t.netTrip}</dt><dd>{format.rupees(estimate.netPerTrip, 0)}</dd></div>
              <div><dt>{t.gainQ}</dt><dd>{estimate.gainPerQuintal == null ? t.unknown : `${format.rupees(estimate.gainPerQuintal, 2, true)}${t.unitQ}`}</dd></div>
            </>}
          </dl>
          <p className="meta">{manual !== undefined ? t.manual : distance == null ? t.unknown : <>{illustrative ? t.exampleOrigin : t.origin}<Sep />{districtName}</>}</p>
          <p className="meta" lang="en">{quote.variety}<Sep />{quote.grade}</p>
        </details>
      </li>
    )
  }

  const detailMarket = detailId ? localMarkets.find(({ id }) => id === detailId) : undefined
  const detailQuote = detailId ? lookup.get(detailId) : undefined
  const detailEstimate = result.ranked.find(({ mandiId }) => mandiId === detailId)
  const detailOverride = detailId ? overrides[detailId] : undefined
  const returnRoute = view === 'map' ? '#/map' : '#/'

  function confirmLot() {
    if (!lot) return
    saveLot({ ...lot, cropId: crop.id, districtId: district.id, confirmed: true })
    setAnnouncement(t.lotConfirmed)
    setChangingLot(false)
    requestAnimationFrame(() => lotSummary.current?.focus())
  }

  const lotPanel = lot && (
    <details id="lot-options" className="lot-panel" open={changingLot} onToggle={(event) => setChangingLot(event.currentTarget.open)}>
      <summary ref={lotSummary}><span>{t.chooseLot}: {lotLabel}</span>
        <span className="lot-change">{t.changeLot}<ChevronDown size={16} aria-hidden="true" /></span></summary>
      <div className="lot-edit stack compact">
        {(options.length > 1 || (options.length > 0 && !matching.length)) && <label className="lot-picker">
          <span className="meta">{t.lotVariety} / {t.lotGrade}</span>
          <select value={selectedKey} onChange={({ target }) => {
            const selection = options.find((option) => lotKey(option) === target.value)
            if (selection) saveLot({ ...selection, cropId: crop.id, districtId: district.id, confirmed: false })
          }}>
            {!matching.length && <option value={selectedKey} disabled>{lot.variety}, {lot.grade}</option>}
            {options.map((option) => <option lang="en" key={lotKey(option)} value={lotKey(option)}>{option.variety}, {option.grade}</option>)}
          </select>
        </label>}
        <p className="meta">{t.lotNote}</p>
        {matching.length > 0 && (lotConfirmed ? <p className="meta">{t.lotConfirmed}</p> : <button className="button" onClick={confirmLot}>{t.confirmLot}</button>)}
      </div>
    </details>
  )

  const ranking = <>
    {result.ranked.length > 0 && <section className="ranking" ref={rankingRef}>
      <header className="ranking-title"><h2>{matching.length === 1 ? t.reported : t.nearby}</h2><p className="meta">{t.afterCosts}</p></header>
      <ol className="rank-list" role="list">{result.ranked.slice(0, 5).map((estimate, index) => {
        const market = markets.find(({ id }) => id === estimate.mandiId)
        const quote = lookup.get(estimate.mandiId)
        return market && quote ? row(market, quote, estimate, matching.length > 1 ? index + 1 : undefined) : null
      })}</ol>
    </section>}
    {matching.some(({ marketId }) => !result.ranked.some(({ mandiId }) => mandiId === marketId)) &&
      <section className="ranking">
        <header className="ranking-title"><h2>{t.reported}</h2><p className="meta">{t.missingCosts}</p></header>
        <ul className="rank-list" role="list">{matching.map((quote) => {
          if (result.ranked.some(({ mandiId }) => mandiId === quote.marketId)) return null
          const market = localMarkets.find(({ id }) => id === quote.marketId)
          return market ? row(market, quote) : null
        })}</ul>
      </section>}
  </>
  const comparisonDate = <div className="context-strip">{dateChip()}</div>

  if (view === 'alerts') {
    const quotedGain = fresh && leading && leading.gainPerTrip !== null && leading.gainPerTrip > 0 ? leading.gainPerTrip : null
    const alertPreview: AlertPreview | undefined = quotedGain !== null && leadingMarket && baseline
      ? { market: leadingMarket.names[language], crop: lotName || crop.names[language], gain: quotedGain, baseline: baseline.names[language], load, date: arrivalDate,
        exceedsMinimumGain: result.leadingExceedsMinimumGain }
      : undefined
    return <Suspense fallback={<p role="status">{t.loading}</p>}><Alerts settings={settings} format={format} t={t}
      preview={alertPreview} confirmed={lotConfirmed} selected illustrative={illustrative} change={changeAlert} /></Suspense>
  }

  if (view === 'map') {
    const prices: MapMarket[] = result.ranked.slice(0, 5).flatMap((estimate) => {
      const market = markets.find(({ id }) => id === estimate.mandiId)
      return market ? [{ market, price: estimate.netPerQuintal, winner: estimate.mandiId === best?.mandiId, net: true }] : []
    })
    if (prices.length === 0) {
      for (const quote of matching.slice(0, 5)) {
        const market = localMarkets.find(({ id }) => id === quote.marketId)
        if (market) prices.push({ market, price: quote.modal, winner: false, net: false })
      }
    }
    return <article className="map-page stack">
      <Suspense fallback={<p role="status">{t.loading}</p>}><MarketMap district={district} districts={release.catalogue.districts}
        markets={prices} cropName={crop.names[language]} {...{ language, format, t, freshness, arrivalDate, changeLanguage }} /></Suspense>
      {matching.length ? ranking : <p className="notice">{t.noQuotes}</p>}
      {detailSheet()}
    </article>
  }

  function detailSheet() {
    if (!detailId) return null
    if (!detailMarket || !detailQuote) return <Suspense fallback={<p role="status">{t.loading}</p>}>
      <DetailSheet key={detailId} title={t.noQuotes} returnRoute={returnRoute} t={t}>
        <p>{detailMarket?.names[language]}{detailMarket && lotName && <Sep />}{lotName}</p>
      </DetailSheet>
    </Suspense>
    const origin = detailOverride?.oneWayKm !== undefined ? t.manual : `${illustrative ? t.exampleOrigin : t.origin} · ${districtName}`
    return <Suspense fallback={<p role="status">{t.loading}</p>}><MandiDetail
      key={`${release.manifest.releaseId}/${detailId}/${selectedKey}`} {...{
        release, district, cropId: crop.id, market: detailMarket, quote: detailQuote, estimate: detailEstimate,
        origin, currentDate, language, format, t, returnRoute, lotName: lotName || undefined,
        feeSource: detailOverride?.feePct !== undefined ? t.overrideFee : detailMarket.feeSource ?? (illustrative ? t.exampleFee : t.unknown),
      }} /></Suspense>
  }

  function openLot(event: MouseEvent) {
    if (event.currentTarget instanceof HTMLAnchorElement) event.preventDefault()
    setChangingLot(true)
    lotSummary.current?.focus()
  }

  const answerName = answerMarket?.names[language]
  const leadingQuote = leading ? lookup.get(leading.mandiId) : undefined
  const highestQuote = answer ? undefined : matching.reduce<Quote | undefined>(
    (highest, quote) => !highest || quote.modal > highest.modal ? quote : highest, undefined,
  )
  const highestQuotedMarket = localMarkets.find(({ id }) => id === highestQuote?.marketId)
  const loneQuote = matching.length === 1 ? matching[0] : undefined
  const threshold = best && `${result.exceedsMinimumGain ? t.aboveMinimum : t.belowMinimum} ${format.rupees(trip.minimumGainPerTrip, 0)}${t.unitTrip}`

  return (
    <article className="today stack">
      <header className="today-header rise">
        <div className="today-greeting"><p>{t.namaste}<Sep /><time dateTime={currentDate}>{format.weekdayDate(currentDate)}</time></p>
          <h1 ref={title} tabIndex={-1}>{fresh ? t.todayHeadline : t.savedHeadline}</h1></div>
        <div className="context-chips">
          <button className="chip" aria-label={`${districtName}, ${t.changeArea}`} onClick={changeArea}><MapPin size={17} aria-hidden="true" />{districtName}</button>
          <button className="chip" onClick={lot ? openLot : changeArea}><Leaf size={17} aria-hidden="true" />{lotLabel ? <span>{lotLabel}</span> : crop.names[language]}</button>
          {markets.length > 0 ? <button className="chip" onClick={openEditor}>
            <Scale size={17} aria-hidden="true" />{load}</button> : <span className="chip"><Scale size={17} aria-hidden="true" />{load}</span>}
        </div>
      </header>
      {((!answer && !fresh) || matching.length === 0) && comparisonDate}
      {matching.length === 0 ? <>
        <section className="state-panel">
          <Store size={28} aria-hidden="true" /><h2>{t.noQuotes}</h2><p>{t.noQuotesBody}</p>
        </section>
        {lotPanel}
      </> : <>
        <section className="hero rise" data-answer={Boolean(answer)} data-winner={Boolean(best)} data-stale={stale}>
          {best && <svg className="hero-pulse" viewBox="0 0 354 80" preserveAspectRatio="none" aria-hidden="true">
            <path pathLength="1" d="M0 54H92L104 54L114 18L126 72L138 36L146 54H232L244 54L254 24L264 70L274 46L282 54H354" />
          </svg>}
          <p className="hero-tag">{best && <i aria-hidden="true" />}{answer && stale
            ? <span>{staleTag}<Sep /><time dateTime={arrivalDate}>{format.shortDate(arrivalDate)}</time></span>
            : best ? verified && !missesArrivalWindow ? t.sellToday : t.best : answer ? t.estimateTag : t.comparison}</p>
          {answerName && answer ? <>
            <div className="hero-answer">
              <h2>{answerName}</h2>
              <p className="hero-subtitle">{answerDistrict?.names[language]}
                {verified && <><Sep />{fill(t.fieldChecked, { date: format.shortDate(verified.validatedOn) })}</>}</p>
              <p className="answer-gain amount">
                <CountUp value={answer.gainPerTrip} format={format} />
                <span className="gain-caption">{t.moreThisTrip}</span>
              </p>
              {stale && <p className="hero-caution">{t.checkPrices}</p>}
              {arrivalDate > currentDate && <p className="hero-caution">{t.futureNote}</p>}
              {verified && missesArrivalWindow && <p className="hero-caution">{fill(t.arrivalWindowMissed, { time: verified.latestArrivalIST })}</p>}
            </div>
            <div className="route-strip">
              <p>{format.number(answer.oneWayKm)} {t.km}<Sep />{fill(t.approxMinutes, { minutes: format.number(Math.round(travelMinutes)) })}
                {answerRoute && !farmerDistance && <><Sep />{exampleDistanceIds.has(answer.mandiId) ? t.exampleDistance : t[answerRoute.method]}</>}</p>
              <div><span>{farmerDistance ? t.manual : fill(t.districtCentre, { district: districtName })}</span><span className="route-track" aria-hidden="true"><i /><b><Truck size={14} /></b></span><span>{answerName}</span></div>
            </div>
          </> : <>
            {highestQuotedMarket && <h2>{highestQuotedMarket.names[language]}</h2>}
            {highestQuote && !loneQuote && <p>{t.topQuote}<Sep />{format.rupees(highestQuote.modal)}{t.unitQ}</p>}
            {loneQuote && <p className="hero-single amount">{format.rupees(loneQuote.modal)}{t.unitQ}<Sep />{t.modal}</p>}
            <p>{markets.length ? status : t.noCoveredMandis}</p>
            {stale && <p>{t.checkPrices}</p>}
            {arrivalDate > currentDate && <p>{t.futureNote}</p>}
          </>}
          {lot && <div className="hero-lot">
            <p>{assumed ? t.assumedLot : t.chooseLot} <b>{lotLabel}</b>{assumed && t.confirmLotSuffix}</p>
            {lotConfirmed ? <span className="confirmed"><Check size={17} aria-hidden="true" />{t.confirmedShort}</span>
              : <button aria-label={`${t.confirmShort}. ${t.confirmAssumedLot}`} className="button primary" onClick={confirmLot}>{t.confirmShort}</button>}
            <a className="hero-lot-change" href="#lot-options" onClick={openLot}>{t.changeLot}</a>
          </div>}
          {answer && illustrative && <p className="hero-example">{t.exampleEstimate}</p>}
          <div className="hero-source">
            {(fresh || answer) && <a className="hero-source-link date-link" href="#/health">
              <Clock3 size={15} aria-hidden="true" />
              <span><SeparatedText text={t.governmentSource} />{!stale && <><Sep /><span className="context-strip">{freshness}<Sep /><time dateTime={arrivalDate}>{format.shortDate(arrivalDate)}</time></span></>}</span>
            </a>}
            {!fresh && !answer && <p><SeparatedText text={t.governmentSource} /></p>}
            {baseline && <p className="baseline">{fill(t.versusMarket, { market: baseline.names[language] })}</p>}
          </div>
        </section>
        {leading && leadingMarket && leadingQuote && <Receipt estimate={leading} market={leadingMarket.names[language]} modal={leadingQuote.modal}
          baseline={baseline?.names[language]} baselineEstimate={baselineEstimate} winner={Boolean(best)} vehicle={vehicle?.names[language]}
          threshold={threshold || undefined} {...{ load, format, t }} />}
        {markets.length > 0 && <section className="trip-row">
          <span className="trip-icon"><Truck size={24} aria-hidden="true" /></span>
          <div><h2>{vehicle && <>{vehicle.names[language]}<Sep /></>}{load}</h2>
            <p className="meta">{rate == null ? t.missingCosts : `${format.number(rate)} ${t.rateUnit}`}</p></div>
          <button className="button soft" onClick={openEditor}>{t.edit}</button>
        </section>}
        {ranking}
        {lotPanel}
      </>}
      <footer className="data-note meta">
        <p>{t.capture}<Sep /><time dateTime={fetchedAt}>{format.timestamp(fetchedAt)} IST</time></p>
        {baseline && <p>{illustrative ? t.exampleBaseline : t.baseline}<Sep />{baseline.names[language]}
          {baselineDistance != null && <><Sep />{format.number(baselineDistance)} {t.km}<Sep />{baselineMethod}</>}</p>}
        {baselineDistance != null && <p>{baselineOverride !== undefined ? t.manual : <>{illustrative ? t.exampleOrigin : t.origin}<Sep />{districtName}</>}</p>}
        <p>{illustrative ? t.exampleCaution : t.verifyTrip}</p>
        <p>{t.rateNote}</p>
        <p>{t.unitExplained}</p>
      </footer>
      <p className="sr-only" aria-live="polite">{announcement}</p>
      {draft && <Suspense fallback={<p role="status">{t.loadingTrip}</p>}><TripEditor trip={draft} districtId={district.id} vehicles={vehicles} markets={markets} routes={routes} exampleDistanceIds={exampleDistanceIds}
        language={language} t={t} format={format} preview={preview} change={setDraft} close={closeEditor} /></Suspense>}
      {detailSheet()}
    </article>
  )
}
