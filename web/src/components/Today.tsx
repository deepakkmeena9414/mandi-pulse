import { Fragment, lazy, Suspense, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import { Check, Clock3, Info, Leaf, MapPin, Scale, Store, Truck } from 'lucide-react'
import type { Catalogue, District, ReleaseBundle, Market, Quote, Route } from '../lib/contracts'
import { districtCentreLabel, lotDisplayParts } from '../lib/display-labels'
import { distanceLabel } from '../lib/distance-label'
import type { V2Comparison } from '../lib/published-v2'
import { ObservationDate } from './NationalDated'
import type { Formatters } from '../lib/format'
import { allQuotes, districtMarkets, lotKey, lotOptions, sameLot } from '../lib/market-data'
import type { Settings, TripSettings } from '../lib/settings'
import { shellUpdates } from '../lib/shell-update'
import { compareTrips, tripEstimator } from '../lib/trip'
import type { TripEstimate } from '../lib/trip'
import type { ComparisonMessages as Messages } from '../i18n/en-comparison'

import { shiftDate } from '../lib/calendar'
import { exampleFeePct, exampleFreightRate, pilotExample } from '../lib/example-costs'
import { fill } from '../i18n/fill'
import { ScreenCopy } from '../i18n/ScreenCopy'
import { CountUp } from './CountUp'
import { Sep, SeparatedText, TextSep } from './Sep'
import { DetailSheet } from './DetailSheet'
import { LazyPanel, PanelBoundary } from './LazyPanel'
import type { AlertPreview } from './Alerts'

const nationalBuild = import.meta.env.MODE === 'national'

const NationalTrip = lazy(() => import('./NationalTrip'))
const NationalMandi = lazy(() => import('./NationalMandi'))
const Receipt = lazy(() => import('./Receipt').then(({ Receipt }) => ({ default: Receipt })))
const TripEditor = lazy(() => import('./TripEditor').then(({ TripEditor }) => ({ default: TripEditor })))
const MandiDetail = lazy(() => import('./MandiDetail').then(({ MandiDetail }) => ({ default: MandiDetail })))

const MarketMap = lazy(() => import('./MarketMap').then(({ ComparisonMap }) => ({ default: ComparisonMap })))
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
  selectCrop: (cropId: string) => void
  detailId?: string
  view: 'today' | 'map' | 'alerts'
  changeAlert: (trip: TripSettings, alertWhenPays: boolean) => void
  focusLot: boolean
  currentDate: string
  now: number
  format: Formatters
  t: Messages
  national?: V2Comparison
  nationalCheckConfirmed?: boolean
  gross?: () => void
  nearbyDistrict?: (id: string) => void
}

export function Today({ release, district, crop, settings, saveTrip, saveLot, changeArea, selectCrop, currentDate, now, format, t, detailId, view, changeAlert, focusLot, national, nationalCheckConfirmed, gross, nearbyDistrict }: Props) {
  const { language } = settings
  const Separator = nationalBuild ? TextSep : Sep
  const [draft, setDraft] = useState<TripSettings | null>(null)
  const [changingLot, setChangingLot] = useState(false)
  const [showInfo, setShowInfo] = useState(false)
  const lotOptionsId = useId()
  const staleAdviceId = useId()
  const changeLotButton = useRef<HTMLButtonElement>(null)
  const confirmButton = useRef<HTMLButtonElement>(null)
  const confirmStatus = useRef<HTMLSpanElement>(null)
  const focusConfirmation = useRef(false)
  const [announcement, setAnnouncement] = useState('')
  const [sparksNear, setSparksNear] = useState(false)
  const rankingRef = useRef<HTMLElement>(null)
  const edit = useRef<HTMLButtonElement | null>(null)
  const releaseEditor = useRef<(() => void) | null>(null)
  useLayoutEffect(() => () => releaseEditor.current?.(), [])
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (view !== 'today') return
    if (focusLot && confirmButton.current) confirmButton.current.focus()
    else title.current?.focus({ preventScroll: true })
  }, [view, focusLot])
  useLayoutEffect(() => {
    if (focusConfirmation.current && confirmStatus.current) {
      confirmStatus.current.focus({ preventScroll: true })
      focusConfirmation.current = false
    }
  })


  const { arrivalDate, fetchedAt } = release.manifest
  const trip = draft ?? settings.trip
  const catalogueVehicles = release.catalogue.vehicles
  const districtName = district.names[language]
  const covered = districtMarkets(release, district, crop.id)
  const stateMarkets = release.markets[district.stateId]?.markets ?? []
  const localDistricts = new Set([district.id, ...district.neighbourIds])
  const localMarkets = stateMarkets.filter((market) => market.displayDistrictId !== null && localDistricts.has(market.displayDistrictId))
  const localIds = new Set(localMarkets.map(({ id }) => id))
  const shard = release.quotes.find(({ stateId, cropId }) => stateId === district.stateId && cropId === crop.id)
  const quotes = allQuotes(shard).filter(({ marketId }) => localIds.has(marketId))
  const options = lotOptions(quotes)
  const savedLot = settings.lot?.cropId === crop.id && settings.lot.districtId === district.id ? settings.lot : null
  const pilotDistrict = district.id === pilotExample.districtId && crop.id === pilotExample.cropId
  const publishedRoutes = release.routes[district.id]?.routes ?? []
  const overrides = trip.overridesByDistrict[district.id] ?? {}
  const oneWayKm = (id: string, routes = publishedRoutes) =>
    overrides[id]?.oneWayKm ?? routes.find(({ marketId }) => marketId === id)?.oneWayKm ?? null
  const coveredIds = new Set(covered.map(({ id }) => id))
  const pilotFixture = !nationalBuild && release.manifest.releaseId === pilotExample.fixtureReleaseId && pilotDistrict
  const pilotLot = nationalBuild ? undefined : savedLot ??
    (pilotFixture ? options.find((option) => sameLot(option, pilotExample.lot)) : undefined) ??
    lotOptions(quotes.filter(({ marketId }) => coveredIds.has(marketId) && oneWayKm(marketId) !== null))[0] ?? options[0]
  const illustrative = pilotFixture && Boolean(pilotLot && sameLot(pilotLot, pilotExample.lot))
  const exampleRoutes: Route[] = illustrative ? Object.entries(pilotExample.routes).map(([marketId, oneWayKm]) =>
    ({ marketId, oneWayKm, method: 'estimated' as const, asOf: null })) : []
  const markets = illustrative ? localMarkets.filter(({ id }) => Object.hasOwn(pilotExample.routes, id)) : covered
  const vehicles = catalogueVehicles
  const vehicle = vehicles.find(({ id }) => id === trip.vehicleId)
    ?? vehicles.find(({ id }) => illustrative && id === pilotExample.vehicleId) ?? vehicles[0]
  const rate = vehicle ? trip.rates[vehicle.id] ?? vehicle.ratePerVehicleKm ?? exampleFreightRate(vehicle.id) : null
  const exampleRate = vehicle && trip.rates[vehicle.id] === undefined && rate !== null
    && (vehicle.ratePerVehicleKm === null || vehicle.source === 'illustrative')
  const exampleDefaults = exampleRoutes.filter(({ marketId }) => !publishedRoutes.some((route) => route.marketId === marketId))
  const routes = [...publishedRoutes, ...exampleDefaults]
  const exampleDistanceIds = new Set(exampleDefaults.map(({ marketId }) => marketId))
  const tripInputs = { ...trip, ratePerVehicleKm: rate }
  const costedMarkets = new Map(markets.map((market) => [market.id, {
    mandiId: market.id,
    oneWayKm: oneWayKm(market.id, routes),
    feePct: overrides[market.id]?.feePct ?? market.feePct ?? (nationalBuild ? null : exampleFeePct),
  }]))
  const pickRankableLot = () => {
    const estimate = tripEstimator(tripInputs)
    return lotOptions(quotes.filter(({ marketId, modal }) => {
      const costs = costedMarkets.get(marketId)
      return costs && estimate({ ...costs, modalPerQuintal: modal }) !== null
    }))[0]
  }
  const lot = savedLot ?? (nationalBuild ? pickRankableLot() : pilotLot) ?? options[0]
  const selectedKey = lot ? lotKey(lot) : ''
  const cropName = crop.names[language]
  const displayLot = (selection: typeof options[number]) => lotDisplayParts(crop, selection, language, t.gradeA)
  const [, variety, grade] = lot ? displayLot(lot) : [cropName, '', '']
  const lotParts = [cropName, variety, grade].filter(Boolean)
  const lotName = lotParts.join(' · ')
  const lotLabel = (suffix = '') => lotParts.map((part, index) => {
    const ending = index === lotParts.length - 1 ? suffix : ''
    return <Fragment key={index}>
      {index > 0 && <Separator />}
      <span className={index > 0 ? 'lot-qualifier' : undefined}>
        <SeparatedText text={part} questionSuffix={ending} />
      </span>
    </Fragment>
  })
  const pickerLotLabel = (selection: typeof options[number]) => {
    const [name, variety, grade] = displayLot(selection)
    return [name, [variety, grade].filter(Boolean).join(' / ')].filter(Boolean).join(' · ').replace(/\s*·\s*/g, ' · ')
  }
  const lotConfirmed = savedLot?.confirmed === true
  const matching = lot ? quotes.filter((quote) => sameLot(lot, quote)) : []
  const dateOf = (quote: Quote) => quote.arrivalDate ?? arrivalDate
  const latestQuoteDate = matching.reduce<string | undefined>((latest, quote) => {
    const date = dateOf(quote)
    return latest === undefined || date > latest ? date : latest
  }, undefined)
  const fresh = arrivalDate === currentDate && latestQuoteDate === currentDate
  const alternativeCrops = release.catalogue.crops.filter(({ id, stateIds }) =>
    id !== crop.id && stateIds.includes(district.stateId) && shard?.availableCropIds?.includes(id))
  const lookup = new Map(matching.map((quote) => [quote.marketId, quote]))
  const candidates = [...costedMarkets.values()].map((costs) => ({
    ...costs, modalPerQuintal: lookup.get(costs.mandiId)?.modal ?? null,
  }))
  const result = compareTrips(candidates, tripInputs, { fresh, lotConfirmed: lotConfirmed && !illustrative })
  useEffect(() => {
    if (!rankingRef.current || sparksNear || nationalBuild) return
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
  const leadingQuote = leading ? lookup.get(leading.mandiId) : undefined
  const baselineQuote = result.baselineId ? lookup.get(result.baselineId) : undefined
  const answer = result.ranked.length >= 2 && leading?.gainPerTrip != null
    ? { ...leading, gainPerTrip: leading.gainPerTrip } : null
  const baselineLeads = answer !== null && answer.mandiId === result.baselineId
  const runnerUp = result.ranked[1]
  const comparisonQuote = baselineLeads && runnerUp ? lookup.get(runnerUp.mandiId) : baselineQuote
  const currentComparison = fresh && Boolean(leadingQuote && comparisonQuote)
    && !leadingQuote?.carriedForward && !comparisonQuote?.carriedForward
  const runnerUpMarket = markets.find(({ id }) => id === runnerUp?.mandiId)
  const runnerUpName = runnerUpMarket?.names[language]
  const runnerUpGain = runnerUp?.gainPerTrip
  const nearestBest = baselineLeads && runnerUpGain != null && runnerUpName !== undefined
    && result.ranked.length === candidates.filter(({ modalPerQuintal }) => modalPerQuintal !== null).length
  const nearestMargin = nearestBest && (runnerUpGain < 0
    ? fill(t.nearestMargin, { market: runnerUpName, gain: -runnerUpGain < 1
      ? `<${format.rupees(1)}` : format.rupees(-runnerUpGain, 0) })
    : fill(t.nearestTie, { market: runnerUpName }))
  const answerMarket = markets.find(({ id }) => id === answer?.mandiId)
  const answerRoute = routes.find(({ marketId }) => marketId === answer?.mandiId)
  const farmerDistance = answer && overrides[answer.mandiId]?.oneWayKm !== undefined
  const travelMinutes = answer ? answer.oneWayKm * 60 / 36 : 0
  const baseline = markets.find(({ id }) => id === result.baselineId)
  function usesExampleFee(market: Market) {
    return overrides[market.id]?.feePct === undefined && ((!nationalBuild && market.feePct === null) || market.feeSource === 'illustrative')
  }
  function usesExampleCosts(market: Market) {
    return exampleRate || usesExampleFee(market) || (baseline !== undefined && usesExampleFee(baseline))
  }
  const answerUsesExampleCosts = answerMarket && (usesExampleCosts(answerMarket)
    || (nearestBest && runnerUpMarket && usesExampleCosts(runnerUpMarket)))
  const best = currentComparison ? result.best : null
  const verified = best && !baselineLeads && lot && !answerUsesExampleCosts ? release.rules.validatedRoutes.find((entry) =>
    entry.districtId === district.id && entry.baselineId === baseline?.id && entry.marketId === best.mandiId
    && entry.cropId === crop.id && sameLot(entry, lot) && entry.validatedOn <= currentDate && entry.validThrough >= currentDate
  ) : undefined
  const missesArrivalWindow = verified && now + travelMinutes * 60_000
    > Date.parse(`${currentDate}T${verified.latestArrivalIST}:00+05:30`)
  const answerDistrict = release.catalogue.districts.find(({ id }) => id === answerMarket?.displayDistrictId)
  const leadingMarket = markets.find(({ id }) => id === leading?.mandiId)
  const baselineEstimate = result.ranked.find(({ mandiId }) => mandiId === baseline?.id)
  const baselineRoute = routes.find(({ marketId }) => marketId === baseline?.id)
  const baselineOverride = baseline ? overrides[baseline.id]?.oneWayKm : undefined
  const baselineDistance = baselineOverride ?? baselineRoute?.oneWayKm
  const baselineMethod = distanceLabel(baselineRoute, baselineOverride, Boolean(baseline && exampleDistanceIds.has(baseline.id)), t)
  const freshness = fresh ? t.freshQuotes : !latestQuoteDate ? t.noQuotes : latestQuoteDate < currentDate ? t.stale : t.future
  const status = result.baselineStatus === 'missing-quote' ? t.missingBaselineQuote
    : result.baselineStatus === 'missing-costs' ? t.missingBaselineCosts
    : result.baselineStatus === 'unknown-distance' ? t.unknownBaseline
    : matching.length === 1 ? t.singleQuote
    : t.comparisonUnavailable
  const load = `${format.number(trip.loadQuintals)} ${t.quintals}`
  const previewEstimate = leading
  const previewName = leadingMarket?.names[language]
  const preview = previewEstimate && previewName
    ? `${previewName} · ${format.rupees(previewEstimate.netPerQuintal, 2)}${t.unitQ} · ${baselineLeads
      ? nearestMargin || t.comparisonUnavailable : previewEstimate.gainPerTrip == null
        ? t.gainUnavailable : `${format.rupees(previewEstimate.gainPerTrip, 0, true)}${t.unitTrip}`}${leadingMarket && (answerUsesExampleCosts || usesExampleCosts(leadingMarket)) ? ` · ${t.withExampleCosts}` : ''}`
    : t.previewUnavailable

  function openEditor(event: MouseEvent<HTMLButtonElement>) {
    const release = shellUpdates.beginEditing()
    if (!release) return
    releaseEditor.current = release
    edit.current = event.currentTarget
    setDraft({ ...settings.trip, vehicleId: vehicle?.id ?? '' })
  }

  function closeEditor(save: boolean, updated = draft) {
    if (save && updated) {
      saveTrip(updated)
      setAnnouncement(`${t.updated} ${preview.replaceAll(" · ", ", ")}`)
    }
    setDraft(null)
    releaseEditor.current?.()
    releaseEditor.current = null
    requestAnimationFrame(() => edit.current?.focus())
  }

  function observation(quote: Quote | undefined) {
    return national?.observations.find((row) => quote && row.marketId === quote.marketId && sameLot(row, quote))
  }

  function rowProvenance(quote: Quote | undefined) {
    const row = observation(quote)
    return row ? <ObservationDate {...{ row, format, t }} /> : null
  }

  function carriedLabel(quote: Quote | undefined) {
    if (!quote?.carriedForward || !quote.arrivalDate) return null
    return <>{nationalBuild ? <time dateTime={quote.arrivalDate}>{fill(t.lastQuoteOn, { date: format.shortDate(quote.arrivalDate) })}</time> : <>{t.stale}<Separator /><time dateTime={quote.arrivalDate}>{format.shortDate(quote.arrivalDate)}</time></>}</>
  }

  function row(market: Market, quote: Quote, estimate: TripEstimate, rank?: number) {
    const route = routes.find(({ marketId }) => marketId === market.id)
    const manual = overrides[market.id]?.oneWayKm
    const distance = manual ?? route?.oneWayKm
    const method = distanceLabel(route, manual, exampleDistanceIds.has(market.id), t)
    const winner = estimate && best?.mandiId === market.id
    const name = market.names[language]
    return (
      <li className="market-row" key={market.id} data-winner={Boolean(winner)}>
        <a className="market-heading" href={`#/mandi/${market.id}${view === 'map' ? '?from=map' : ''}`}>
          {rank !== undefined && <span className="rank">{winner ? <><span aria-hidden="true">★</span><span className="sr-only">{format.number(rank)}</span></> : format.number(rank)}</span>}
          <div className="market-name">
            <h3>{name}</h3>
            <p className="meta">{distance == null ? method : <>{format.number(distance)} {t.km}<Separator /><SeparatedText text={method} /></>}</p>
            {nationalBuild ? rowProvenance(quote) : quote.carriedForward && <p className="meta row-quote-date">{carriedLabel(quote)}</p>}
          </div>
          {!nationalBuild && sparksNear && <PanelBoundary fallback={null}><Suspense fallback={null}><Sparkline
            key={`${release.manifest.releaseId}/${market.id}/${selectedKey}`} manifest={release.manifest}
            stateId={district.stateId} cropId={crop.id} quote={quote} /></Suspense></PanelBoundary>}
          <div className="market-amount">
            <strong className="amount">{format.rupees(estimate.netPerQuintal, 2)}<small>{t.unitQ}</small></strong>
            <span className="meta">
              {market.id === baseline?.id ? t.baselineShort : estimate.gainPerTrip == null ? t.gainUnavailable
                : `${format.rupees(estimate.gainPerTrip, 0, true)}${t.unitTrip}`}
              {usesExampleCosts(market) && <span className="row-example-costs">{t.withExampleCosts}</span>}
            </span>
          </div>
        </a>
      </li>
    )
  }

  const detailMarket = detailId ? localMarkets.find(({ id }) => id === detailId) : undefined
  const detailQuote = detailId ? lookup.get(detailId) : undefined
  const detailEstimate = result.ranked.find(({ mandiId }) => mandiId === detailId)
  const detailOverride = detailId ? overrides[detailId] : undefined
  const detailRoute = routes.find(({ marketId }) => marketId === detailId)
  const returnRoute = view === 'map' ? '#/map' : '#/'
  const backToComparison = () => { window.location.hash = '#/' }

  function confirmLot() {
    if (!lot) return
    focusConfirmation.current = true
    saveLot({ ...lot, cropId: crop.id, districtId: district.id, confirmed: true })
    setChangingLot(false)
  }

  const lotEditor = lot && changingLot && (
      <div id={lotOptionsId} className="lot-edit stack compact">
        <p className="meta">{t.lotNote}</p>
        {(options.length > 1 || (options.length > 0 && !matching.length)) && <label className="lot-picker">
          <span className="meta">{t.lotVariety} / {t.lotGrade}</span>
          <select value={selectedKey} onChange={({ target }) => {
            const selection = options.find((option) => lotKey(option) === target.value)
            if (selection) saveLot({ ...selection, cropId: crop.id, districtId: district.id, confirmed: false })
          }}>
            {!matching.length && <option value={selectedKey} disabled>{pickerLotLabel(lot)}</option>}
            {options.map((option) => <option key={lotKey(option)} value={lotKey(option)}>{pickerLotLabel(option)}</option>)}
          </select>
        </label>}
      </div>
  )

  const lotRow = lot && <>
    <div className="hero-lot">
      <p>{assumed ? t.assumedLot : t.chooseLot} <b>{lotLabel(assumed ? t.confirmLotSuffix : '')}</b></p>
      {lotConfirmed ? <span className="confirmed" ref={confirmStatus} tabIndex={-1} role="status" aria-label={t.lotConfirmed}>
        <Check size={17} aria-hidden="true" />{t.confirmedShort}
      </span> : matching.length > 0 && <button ref={confirmButton} aria-label={`${t.confirmShort}. ${t.confirmAssumedLot}`}
        className="button primary" onClick={confirmLot}>{t.confirmShort}</button>}
      <button ref={changeLotButton} className="hero-lot-change" aria-expanded={changingLot} aria-controls={changingLot ? lotOptionsId : undefined}
        onClick={() => setChangingLot(!changingLot)}>{t.changeLot}</button>
    </div>
    {lotEditor}
  </>

  const unranked = matching.filter(({ marketId }) => !result.ranked.some(({ mandiId }) => mandiId === marketId))
  const candidateById = new Map(candidates.map((candidate) => [candidate.mandiId, candidate]))
  const groups = {
    outsideCropCoverage: [] as Quote[],
    distanceUnknown: [] as Quote[],
    unrankedCosts: [] as Quote[],
    otherLots: quotes.filter((quote) => !lot || !sameLot(lot, quote)),
  }
  for (const quote of unranked) {
    const candidate = candidateById.get(quote.marketId)
    const reason = !candidate ? 'outsideCropCoverage' : candidate.oneWayKm === null ? 'distanceUnknown' : 'unrankedCosts'
    groups[reason].push(quote)
  }
  const localMarketById = new Map(localMarkets.map((market) => [market.id, market]))
  const hasRanks = result.ranked.length > 0
  const ranking = quotes.length > 0 && <section className="ranking" ref={rankingRef}>
    <header className="ranking-title">
      <h2>{hasRanks && matching.length > 1 ? t.nearby : t.reported}</h2>
      {hasRanks && <p className="meta">{t.afterCosts}</p>}
    </header>
    {hasRanks && <ol className="rank-list" role="list">
      {result.ranked.slice(0, view === 'map' ? 12 : 5).map((estimate, index) => {
        const market = markets.find(({ id }) => id === estimate.mandiId)
        const quote = lookup.get(estimate.mandiId)
        return market && quote ? row(market, quote, estimate, matching.length > 1 ? index + 1 : undefined) : null
      })}
    </ol>}
    {Object.entries(groups).map(([group, entries]) => {
      if (!entries.length) return null
      const reason = group as keyof typeof groups
      return <section className="unranked-group" key={reason} aria-label={t[reason]}>
        <h3>{t[reason]}</h3>
        <ul className="rank-list" role="list">
          {entries.map((quote) => {
            const market = localMarketById.get(quote.marketId)!
            const otherLot = reason === 'otherLots'
            const note = otherLot ? displayLot(quote).filter(Boolean).join(' · ')
              : reason === 'outsideCropCoverage' ? t.cropCoverageReason : reason === 'distanceUnknown' ? [t.enterDistance,
                nationalBuild && candidateById.get(market.id)?.feePct === null ? t.nationalFeeUnknown : ''].filter(Boolean).join(' · ')
                : nationalBuild && candidateById.get(market.id)?.feePct === null ? t.nationalFeeUnknown : t.unrankedCosts
            const content = <>
              <div className="market-name"><strong>{market.names[language]}</strong><p className="meta"><SeparatedText text={note} /></p>
                {nationalBuild ? rowProvenance(quote) : quote.carriedForward && <p className="meta row-quote-date">{carriedLabel(quote)}</p>}</div>
              <div className="market-amount">
                <strong className="amount">{format.rupees(quote.modal)}<small>{t.unitQ}</small></strong>
                <span className="meta">{t.modal}</span>
              </div>
            </>
            return <li className="market-row" key={`${market.id}/${lotKey(quote)}`}>
              {otherLot ? <div className="market-heading">{content}</div> :
                <a className="market-heading" href={`#/mandi/${market.id}${view === 'map' ? '?from=map' : ''}`}>{content}</a>}
            </li>
          })}
        </ul>
      </section>
    })}
  </section>
  if (view === 'alerts') {
    const quotedGain = currentComparison && (!nationalBuild || (nationalCheckConfirmed && verified && !missesArrivalWindow)) ? answer?.gainPerTrip ?? null : null
    const nearestSummary = !nationalBuild && currentComparison && nearestMargin && leadingMarket
      ? `${t.nearestBest}. ${leadingMarket.names[language]} · ${nearestMargin}.` : undefined
    const alertPreview: AlertPreview | undefined = quotedGain !== null && quotedGain > 0 && leadingMarket && baseline
      ? { market: leadingMarket.names[language], crop: lotName, gain: quotedGain, baseline: baseline.names[language], load, date: arrivalDate,
        exceedsMinimumGain: result.leadingExceedsMinimumGain }
      : undefined
    return <LazyPanel t={t} back={backToComparison}><ScreenCopy t={t} language={language}>{(t) => <Alerts settings={settings} format={format} t={t}
      preview={alertPreview} nearestSummary={nearestSummary} confirmed={lotConfirmed} canConfirm={matching.length > 0} selected
      exampleCosts={Boolean(answerUsesExampleCosts)} change={changeAlert} />}</ScreenCopy></LazyPanel>
  }

  if (view === 'map') return <article className="map-page stack">
    <LazyPanel t={t} back={backToComparison}><ScreenCopy t={t} language={language}>{(t) => <MarketMap district={district} districts={release.catalogue.districts}
      attribution={release.catalogue.geographyAttribution}
      ranked={result.ranked} localMarkets={localMarketById} winner={best?.mandiId} {...{ lookup, unranked }}
      cropName={lotName} arrivalDate={latestQuoteDate} {...{ language, format, t, freshness }} />}</ScreenCopy></LazyPanel>
    {ranking}
    {detailSheet()}
  </article>

  function detailSheet() {
    if (!detailId) return null
    if (!detailMarket || !detailQuote) return <DetailSheet key={detailId} title={t.noQuotes} onClose={() => window.location.replace(returnRoute)} t={t}>
        <p>{detailMarket?.names[language]}{detailMarket && lotName && <Separator />}<SeparatedText text={lotName} /></p>
    </DetailSheet>
    const manual = detailOverride?.oneWayKm
    const example = exampleDistanceIds.has(detailId)
    const distance = manual ?? detailRoute?.oneWayKm ?? null
    const origin = manual === undefined && distance !== null ? `${example ? t.exampleOrigin : t.origin} · ${districtName}` : undefined
    const distanceMethod = distanceLabel(detailRoute, manual, example, t)
    const row = observation(detailQuote)
    if (nationalBuild && national && row) return <LazyPanel key={detailId} sheet t={t} back={backToComparison}>
      <ScreenCopy t={t} language={language}>{(t) => <NationalMandi comparison={national} row={row} market={detailMarket} {...{ format, t, origin }}
        distance={distance === null ? distanceMethod : `${format.number(distance)} ${t.km} · ${distanceMethod}`}
        name={detailMarket.names[language]} estimate={detailEstimate} {...{ load }}
        feeUnknown={detailMarket.feePct === null && detailOverride?.feePct === undefined}
        exampleRate={exampleRate ? fill(t.exampleAsOf, { date: format.shortDate(vehicle?.asOf ?? arrivalDate) }) : undefined}
        nearest={baseline?.names[language]} close={() => window.location.replace(returnRoute)} />}</ScreenCopy>
    </LazyPanel>
    if (nationalBuild) return null
    return <LazyPanel key={detailId} sheet t={t} back={backToComparison}><ScreenCopy t={t} language={language}>{(t) => <MandiDetail
      key={`${release.manifest.releaseId}/${detailId}/${selectedKey}`} {...{
        release, district, cropId: crop.id, market: detailMarket, quote: detailQuote, estimate: detailEstimate,
        origin, distance, distanceMethod, exampleCosts: usesExampleCosts(detailMarket),
        currentDate, language, format, t, returnRoute, lotName,
        feeSource: detailOverride?.feePct !== undefined ? t.overrideFee
          : detailMarket.feePct === null ? t.exampleFee : detailMarket.feeSource ?? t.unknown,
      }} />}</ScreenCopy></LazyPanel>
  }

  const answerName = answerMarket?.names[language]
  const answerDistrictName = answerDistrict?.names[language]
  const answerSubtitle = answerDistrictName === answerName ? undefined : answerDistrictName
  const routeEnd = !farmerDistance && answerRoute?.destinationMethod === 'district_fallback' && answerDistrict
    ? districtCentreLabel(answerDistrict.names[language], t.districtCentre) : answerName
  const highestQuote = answer ? undefined : matching.reduce<Quote | undefined>(
    (highest, quote) => !highest || quote.modal > highest.modal ? quote : highest, undefined,
  )
  const highestQuotedMarket = localMarkets.find(({ id }) => id === highestQuote?.marketId)
  const heroQuote = answer ? leadingQuote : highestQuote
  const heroDate = heroQuote ? dateOf(heroQuote) : arrivalDate
  const stale = Boolean(heroQuote?.carriedForward) || heroDate < currentDate
  const staleTag = !heroQuote?.carriedForward && heroDate === shiftDate(currentDate, -1) ? t.yesterdayPrice : t.stale
  const heroCapture = heroQuote?.fetchedAt ?? fetchedAt
  const captureTime = format.shortTimestamp(heroCapture)
  const loneQuote = matching.length === 1 ? matching[0] : undefined
  const threshold = best && !baselineLeads
    ? `${result.exceedsMinimumGain ? t.aboveMinimum : t.belowMinimum} ${format.rupees(trip.minimumGainPerTrip, 0)}${t.unitTrip}`
    : undefined

  return (
    <article className="today stack">
      <header className="today-header">
        <div className="today-greeting"><p>{t.namaste}<Separator /><time dateTime={currentDate}>{format.weekdayDate(currentDate)}</time></p>
          <h1 ref={title} tabIndex={-1}>{fresh ? nearestBest && currentComparison ? t.nearestBest : t.todayHeadline : t.savedHeadline}</h1></div>
        <div className="context-chips">
          <button className="chip" aria-label={`${districtName}, ${t.changeArea}`} onClick={changeArea}><MapPin size={17} aria-hidden="true" />{districtName}</button>
          <button className="chip" onClick={lot ? () => { setChangingLot(true); changeLotButton.current?.focus() } : changeArea}><Leaf size={17} aria-hidden="true" /><span>{lotLabel()}</span></button>
          {markets.length > 0 ? <button className="chip" onClick={openEditor}>
            <Scale size={17} aria-hidden="true" />{load}</button> : <span className="chip"><Scale size={17} aria-hidden="true" />{load}</span>}
        </div>
      </header>
      {matching.length === 0 ? <>
        <section className="state-panel">
          <Store size={28} aria-hidden="true" /><h2>{t.noQuotes}</h2>
          {nationalBuild && !shard?.lastQuoteDate && <p>{t.lastQuoteUnknown}</p>}
          {shard?.lastQuoteDate && <p>{fill(t.lastCropQuote, { crop: cropName })}<Separator />
            <time dateTime={shard.lastQuoteDate}>{format.shortDate(shard.lastQuoteDate)}</time></p>}
          {alternativeCrops.length > 0 ? <>
            <p>{t.nearbyCropQuotes}</p>
            <div className="context-chips">{alternativeCrops.map(({ id, names }) =>
              <button className="chip" type="button" key={id} onClick={() => selectCrop(id)}>{names[language]}</button>)}</div>
          </> : <button className="button soft" onClick={changeArea}>{t.changeArea}</button>}
          {nationalBuild && nearbyDistrict && district.neighbourIds.length > 0 && <>
            <p>{t.nearbyDistricts}</p>
            <div className="national-actions">{district.neighbourIds.map((id) => {
              const place = release.catalogue.districts.find((item) => item.id === id)
              return place && <button key={id} className="button" onClick={() => nearbyDistrict(id)}>{place.names[language]}</button>
            })}</div>
          </>}
          {gross && <button className="button" onClick={gross}>{t.reportedPrices}</button>}
        </section>
        {lotRow}
        {ranking}
      </> : <>
        <section className="hero" data-answer={Boolean(answer)} data-winner={Boolean(best)} data-stale={stale}>
          {best && <svg className="hero-pulse" viewBox="0 0 354 80" preserveAspectRatio="none" aria-hidden="true">
            <path pathLength="1" d="M0 54H92L104 54L114 18L126 72L138 36L146 54H232L244 54L254 24L264 70L274 46L282 54H354" />
          </svg>}
          <p className="hero-tag" tabIndex={stale ? 0 : undefined} aria-describedby={stale ? staleAdviceId : undefined}>{best && <i aria-hidden="true" />}{stale
            ? <span>{staleTag}<Separator /><time dateTime={heroDate}>{format.shortDate(heroDate)}</time></span>
            : best && !answerUsesExampleCosts ? verified && !missesArrivalWindow ? t.sellToday : t.best : answer ? t.estimateTag : t.comparison}</p>
          {stale && <span className="sr-only" id={staleAdviceId}>{t.checkPrices}</span>}
          {answerName && answer ? <>
            <div className="hero-answer">
              <h2>{answerName}</h2>
              {(answerSubtitle || verified) && <p className="hero-subtitle">{answerSubtitle}
                {verified && <>{answerSubtitle && <Separator />}{fill(t.fieldChecked, { date: format.shortDate(verified.validatedOn) })}</>}</p>}
              {baselineLeads ? <div className="nearest-answer">
                <p><strong className="amount">{format.rupees(answer.netPerQuintal)}{t.unitQ}</strong><Separator />{t.net}</p>
                <p>{nearestMargin || t.comparisonUnavailable}
                  {nearestMargin && comparisonQuote?.carriedForward && <><Separator />{t.datedEstimate}<Separator />{carriedLabel(comparisonQuote)}</>}
                </p>
                {answerUsesExampleCosts && <small>{t.withExampleCosts}</small>}
              </div> : <div className="answer-gain amount">
                <CountUp value={answer.gainPerTrip} format={format} />
                <div className="gain-caption">{t.moreThisTrip}
                  {answerUsesExampleCosts && <small>{t.withExampleCosts}</small>}</div>
              </div>}
              {(arrivalDate > currentDate || (verified && missesArrivalWindow)) && <p className="hero-caution">
                {arrivalDate > currentDate ? t.futureNote : fill(t.arrivalWindowMissed, { time: verified!.latestArrivalIST })}
              </p>}
            </div>
            <div className="route-strip">
              <p>{format.number(answer.oneWayKm)} {t.km}<Separator />{fill(t.approxMinutes, { minutes: format.number(Math.round(travelMinutes)) })}
                {!farmerDistance && <><Separator /><SeparatedText text={distanceLabel(answerRoute, undefined, exampleDistanceIds.has(answer.mandiId), t)} /></>}</p>
              <div><span>{farmerDistance ? t.manual : districtCentreLabel(districtName, t.districtCentre)}</span><span className="route-track" aria-hidden="true"><i /><b><Truck size={14} /></b></span><span>{routeEnd}</span></div>
            </div>
          </> : <>
            {highestQuotedMarket && <h2>{highestQuotedMarket.names[language]}</h2>}
            {highestQuote && !loneQuote && <p>{t.topQuote}<Separator />{format.rupees(highestQuote.modal)}{t.unitQ}</p>}
            {loneQuote && <p className="hero-single amount">{format.rupees(loneQuote.modal)}{t.unitQ}<Separator />{t.modal}</p>}
            <p>{markets.length ? status : t.noCoveredMandis}</p>
            {arrivalDate > currentDate && <p>{t.futureNote}</p>}
          </>}
          {lotRow}
          {nationalBuild && rowProvenance(heroQuote)}
          <div className="hero-source">
            <a className="hero-source-link date-link" href="#/health">
              <Clock3 size={15} aria-hidden="true" />
              <span>{freshness}{latestQuoteDate && <><Separator /><time dateTime={latestQuoteDate}>{format.shortDate(latestQuoteDate)}</time></>}
                {baseline && <><Separator /><span className="baseline">{nationalBuild ? `${t.baseline} · ${baseline.names[language]}` : baselineLeads ? t.baseline : fill(t.versusMarket, { market: baseline.names[language] })}
                  {!baselineLeads && baselineQuote?.carriedForward && <><Separator />{carriedLabel(baselineQuote)}</>}</span></>}
              </span>
            </a>
          </div>
        </section>
        {nationalBuild && leading && leadingQuote && <details className="national-receipt">
          <summary>{t.howCalculated}</summary>
          <dl className="stack compact">
            <div><dt>{t.modal}</dt><dd>{format.rupees(leadingQuote.modal)}{t.unitQ}</dd></div>
            <div><dt>{t.transport} · {format.number(2 * leading.oneWayKm)} {t.km}</dt><dd>{format.rupees(leading.freightPerQuintal)}{t.unitQ}</dd></div>
            <div><dt>{t.feeOnGross}</dt><dd>{format.rupees(leading.feePerQuintal)}{t.unitQ}
              {leadingMarket?.feeAsOf && overrides[leading.mandiId]?.feePct === undefined && <> · {format.date(leadingMarket.feeAsOf)}</>}</dd></div>
            <div><dt>{t.origin}</dt><dd>{overrides[leading.mandiId]?.oneWayKm === undefined ? districtName : t.manual}</dd></div>
            <div><dt>{t.netTrip} · {load}</dt><dd>{format.rupees(leading.netPerTrip)}</dd></div>
          </dl>
          <p>{t.rateNote}</p>
        </details>}
        {!nationalBuild && leading && leadingMarket && leadingQuote && <Suspense fallback={null}><ScreenCopy t={t} language={language}>{(t) => <Receipt estimate={leading} market={leadingMarket.names[language]} modal={leadingQuote.modal}
          baseline={baseline?.names[language]} baselineEstimate={baselineEstimate} winner={Boolean(best)} vehicle={vehicle?.names[language]}
          exampleFee={leadingMarket.feePct === null && overrides[leadingMarket.id]?.feePct === undefined}
          priceDate={carriedLabel(leadingQuote)} baselineDate={carriedLabel(baselineQuote)}
          threshold={threshold} {...{ load, format, t }} />}</ScreenCopy></Suspense>}
        {markets.length > 0 && <section className="trip-row">
          <span className="trip-icon"><Truck size={24} aria-hidden="true" /></span>
          <div><h2>{vehicle && <>{vehicle.names[language]}<Separator /></>}{load}</h2>
            <p className="meta">{rate == null ? t.missingCosts : <>{format.number(rate)} {t.rateUnit}
              {exampleRate && <><Separator />{nationalBuild ? fill(t.exampleAsOf, { date: format.shortDate(vehicle?.asOf ?? arrivalDate) }) : t.sampleCost}</>}</>}</p></div>
          <button className="button soft" onClick={openEditor}>{t.edit}</button>
        </section>}
        {ranking}
      </>}
      <footer className="data-note">
        <div className="source-info meta">
          <a href="#/about">{t.sourceShort}<Separator /><time dateTime={heroCapture}>{captureTime}</time></a>
          <button onClick={() => setShowInfo(true)} aria-haspopup="dialog">
            <Info size={15} aria-hidden="true" />{t.howCalculated}
          </button>
        </div>
      </footer>
      {showInfo && <DetailSheet title={t.howCalculated} onClose={() => setShowInfo(false)} t={t}>
        <div className="calculation-info stack compact">
          <p><SeparatedText text={t.governmentSource} />{heroQuote && <><Separator /><time dateTime={heroDate}>{format.date(heroDate)}</time></>}</p>
          <p>{t.capture}<Separator /><time dateTime={heroCapture}>{format.timestamp(heroCapture)} IST</time></p>
          {stale && <p>{t.checkPrices}</p>}
          <p>{illustrative ? t.exampleBaseline : t.baseline}<Separator />{baseline?.names[language] ?? t.unknown}
            {baselineDistance != null && <><Separator />{format.number(baselineDistance)} {t.km}<Separator /><SeparatedText text={baselineMethod} /></>}</p>
          {baselineDistance != null && <p>{baselineOverride !== undefined ? t.manual : <>{illustrative ? t.exampleOrigin : t.origin}<Separator />{districtName}</>}</p>}
          <p>{illustrative ? t.exampleCaution : t.verifyTrip}</p>
          <p>{t.rateNote}</p>
          <p>{t.unitExplained}</p>
        </div>
      </DetailSheet>}
      <p className="sr-only" aria-live="polite">{announcement}</p>
      {draft && nationalBuild && <LazyPanel t={t} back={() => closeEditor(false)} sheet reopen loading={t.loadingTrip}>
        <ScreenCopy t={t} language={language}>{(t) => <NationalTrip {...{ trip: draft, districtId: district.id, vehicles, markets, routes, language, t, format, preview }}
          change={setDraft} save={(updated) => closeEditor(true, updated)} close={() => closeEditor(false)} />}</ScreenCopy>
      </LazyPanel>}
      {draft && !nationalBuild && <LazyPanel t={t} back={() => closeEditor(false)} sheet reopen loading={t.loadingTrip}><ScreenCopy t={t} language={language}>{(t) => <TripEditor trip={draft} districtId={district.id} vehicles={vehicles} markets={markets} routes={routes} exampleDistanceIds={exampleDistanceIds}
        language={language} t={t} format={format} preview={preview} change={setDraft} close={closeEditor} />}</ScreenCopy></LazyPanel>}
      {detailSheet()}
    </article>
  )
}
