import { useEffect, useRef, useState } from 'react'
import { CalendarDays, ChevronDown, Clock3, MapPin, Settings2, Store, Truck } from 'lucide-react'
import type { Catalogue, District, FixtureRelease, Market, Quote } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import { districtMarkets, lotKey, lotOptions, sameLot } from '../lib/market-data'
import type { Settings, TripSettings } from '../lib/settings'
import { compareTrips } from '../lib/trip'
import type { TripEstimate } from '../lib/trip'
import type { Messages } from '../i18n/en'
import { TripEditor } from './TripEditor'

interface Props {
  release: FixtureRelease
  district: District
  crop: Catalogue['crops'][number]
  settings: Settings
  saveTrip: (trip: TripSettings) => void
  saveLot: (lot: Settings['lot']) => void
  changeArea: () => void
  currentDate: string
  format: Formatters
  t: Messages
}

export function Today({ release, district, crop, settings, saveTrip, saveLot, changeArea, currentDate, format, t }: Props) {
  const { language } = settings
  const [draft, setDraft] = useState<TripSettings | null>(null)
  const [announcement, setAnnouncement] = useState('')
  const edit = useRef<HTMLButtonElement>(null)
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => { title.current?.focus() }, [])

  const { arrivalDate, fetchedAt } = release.manifest
  const trip = draft ?? settings.trip
  const fresh = arrivalDate === currentDate
  const vehicles = release.catalogue.vehicles
  const vehicle = vehicles.find(({ id }) => id === trip.vehicleId) ?? vehicles[0]
  const rates = trip.rates
  const rate = vehicle ? rates[vehicle.id] ?? vehicle.ratePerVehicleKm : null
  const overrides = trip.overridesByDistrict[district.id] ?? {}
  const routes = release.routes[district.id]?.routes ?? []
  const markets = districtMarkets(release, district, crop.id)
  const localIds = new Set(markets.map(({ id }) => id))
  const quotes = release.quotes.find(({ stateId, cropId }) => stateId === district.stateId && cropId === crop.id)
    ?.quotes.filter(({ marketId }) => localIds.has(marketId)) ?? []
  const options = lotOptions(quotes)
  const savedLot = settings.lot?.cropId === crop.id && settings.lot.districtId === district.id ? settings.lot : null
  const lot = options.find((option) => savedLot && sameLot(option, savedLot)) ?? options[0]
  const selectedKey = lot ? lotKey(lot) : ''
  const lotConfirmed = Boolean(lot && savedLot?.confirmed && sameLot(lot, savedLot))
  const matching = lot ? quotes.filter((quote) => sameLot(lot, quote)) : []
  const lookup = new Map(matching.map((quote) => [quote.marketId, quote]))
  const candidates = markets.map((market) => ({
    mandiId: market.id,
    oneWayKm: overrides[market.id]?.oneWayKm ?? routes.find(({ marketId }) => marketId === market.id)?.oneWayKm ?? null,
    feePct: overrides[market.id]?.feePct ?? market.feePct,
    modalPerQuintal: lookup.get(market.id)?.modal ?? null,
  }))
  const result = compareTrips(candidates, { ...trip, ratePerVehicleKm: rate }, { fresh, lotConfirmed })
  const best = markets.find(({ id }) => id === result.best?.mandiId)
  const baseline = markets.find(({ id }) => id === result.baselineId)
  const districtName = district.names[language]
  const baselineRoute = routes.find(({ marketId }) => marketId === baseline?.id)
  const baselineOverride = baseline ? overrides[baseline.id]?.oneWayKm : undefined
  const baselineDistance = baselineOverride ?? baselineRoute?.oneWayKm
  const baselineMethod = baselineOverride !== undefined ? t.manual : baselineRoute ? t[baselineRoute.method] : t.unknown
  const freshness = fresh ? t.fresh : arrivalDate < currentDate ? t.stale : t.future
  const status = result.baselineStatus === 'missing-quote' ? t.missingBaselineQuote
    : result.baselineStatus === 'missing-costs' ? t.missingBaselineCosts
    : result.baselineStatus === 'unknown-distance' ? t.unknownBaseline
    : matching.length === 1 ? t.singleQuote
    : result.ranked.length < 2 ? t.comparisonUnavailable
    : arrivalDate > currentDate ? t.futureNote
    : !fresh ? t.historicalNote : t.confirmToCompare
  const previewEstimate = result.ranked[0]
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
      <span className="chip" data-stale={!fresh}>
        <Icon size={15} aria-hidden="true" />
        {freshness} · <time dateTime={arrivalDate}>{format.date(arrivalDate)}</time>
      </span>
    )
  }

  function row(market: Market, quote: Quote, estimate?: TripEstimate, rank?: number) {
    const route = routes.find(({ marketId }) => marketId === market.id)
    const manual = overrides[market.id]?.oneWayKm
    const distance = manual ?? route?.oneWayKm
    const method = manual !== undefined ? t.manual : route ? t[route.method] : t.unknown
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
          {dateChip()}
          <span className="meta" lang="en">{quote.variety} · {quote.grade}</span>
        </div>
        <details className="breakdown">
          <summary>{t.breakdown}<ChevronDown size={16} aria-hidden="true" /></summary>
          <dl className="row-metrics">
            <div><dt>{t.modal}</dt><dd>{format.rupees(quote.modal, 2)}<small>{t.unitQ}</small></dd></div>
            <div><dt>{t.priceRange}</dt><dd>{format.rupees(quote.min, 2)}–{format.rupees(quote.max, 2)}<small>{t.unitQ}</small></dd></div>
            {estimate && <>
              <div><dt>{t.fee}</dt><dd>{format.rupees(estimate.feePerQuintal, 2)}<small>{t.unitQ}</small></dd></div>
              <div><dt>{t.netTrip}</dt><dd>{format.rupees(estimate.netPerTrip)}</dd></div>
            </>}
          </dl>
          <p className="meta">{manual !== undefined ? t.manual : distance == null ? t.unknown : `${t.origin} · ${districtName}`}</p>
        </details>
      </li>
    )
  }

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
        <span className="chip sample-chip">{t.demo}</span>
      </div>
      {lot && <section className="lot-panel">
        <div>
          <h2 className="section-title">{t.chooseLot}</h2>
          {options.length > 1 ? <label className="lot-picker">
            <span id="lot-label" className="sr-only">{t.lotVariety} / {t.lotGrade}</span>
            <select aria-labelledby="lot-label" value={selectedKey} onChange={({ target }) => {
              const selection = options.find((option) => lotKey(option) === target.value)
              if (selection) saveLot({ ...selection, cropId: crop.id, districtId: district.id, confirmed: false })
            }}>
              {options.map((option) => <option lang="en" key={lotKey(option)} value={lotKey(option)}>{option.variety} · {option.grade}</option>)}
            </select>
          </label> : <p lang="en">{lot.variety} · {lot.grade}</p>}
          <p className="meta">{t.lotNote}</p>
        </div>
        {lotConfirmed ? <span className="chip">{t.lotConfirmed}</span>
          : <button className="button primary" onClick={() => {
            saveLot({ ...lot, cropId: crop.id, districtId: district.id, confirmed: true })
            setAnnouncement(t.lotConfirmed)
            requestAnimationFrame(() => edit.current?.focus())
          }}>{t.confirmLot}</button>}
      </section>}
      {matching.length === 0 ? (
        <section className="state-panel">
          <Store size={28} aria-hidden="true" /><h2>{t.noQuotes}</h2><p>{t.noQuotesBody}</p>
          <button className="button primary" onClick={changeArea}>{t.changeArea}</button>
        </section>
      ) : <>
        <section className="hero" data-winner={Boolean(best && result.best)}>
          {best && result.best ? <>
            <p className="eyebrow"><Store size={17} aria-hidden="true" />{t.best}</p>
            <h2>{best.names[language]}</h2>
            <p className="hero-price amount">{format.rupees(result.best.netPerQuintal, 2)}<small>{t.unitQ}</small></p>
            <p className="meta">{t.net} · {format.rupees(result.best.netPerTrip)}{t.unitTrip}</p>
            <dl className="hero-gains">
              <div><dt>{t.gain}</dt><dd>{format.rupees(result.best.gainPerTrip, 0, true)}<small>{t.unitTrip}</small></dd></div>
              <div><dt>{t.gainQ}</dt><dd>{format.rupees(result.best.gainPerQuintal, 2, true)}<small>{t.unitQ}</small></dd></div>
            </dl>
            <p className="meta">{result.exceedsMinimumGain ? t.aboveMinimum : t.belowMinimum} {format.rupees(trip.minimumGainPerTrip)}{t.unitTrip}</p>
          </> : <>
            <p className="eyebrow"><Store size={17} aria-hidden="true" />{arrivalDate > currentDate ? t.future : !fresh ? t.historical : t.comparison}</p>
            <p>{result.ranked.length === 0 ? t.missingCosts : status}</p>
          </>}
          {dateChip()}
          {baseline && <p className="baseline"><span>{t.baseline}</span> <strong>{baseline.names[language]}{baselineDistance != null && ` · ${format.number(baselineDistance)} ${t.km} · ${baselineMethod}`}</strong></p>}
          <div className="hero-footer">
            <div>
              <p className="meta"><Truck size={16} aria-hidden="true" />{format.number(trip.loadQuintals)} {t.quintals}
                {vehicle && ` · ${vehicle.names[language]}`}
                {rate != null && ` · ${format.number(rate)} ${t.rateUnit}`}</p>
              {baselineDistance != null && <p className="meta">{baselineOverride !== undefined ? t.manual : `${t.origin} · ${districtName}`}</p>}
            </div>
            <button ref={edit} className="button" onClick={() => setDraft({ ...settings.trip, vehicleId: vehicle?.id ?? '' })}>
              <Settings2 size={17} aria-hidden="true" />{t.edit}
            </button>
          </div>
        </section>
        <p className="meta">{t.demoNote}</p>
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
              const market = markets.find(({ id }) => id === quote.marketId)
              return market ? row(market, quote) : null
            })}</ul>
          </section>}
      </>}
      <footer className="data-note meta">
        <p>{t.capture} · <time dateTime={fetchedAt}>{format.timestamp(fetchedAt)} IST</time></p>
        <p>{t.unitExplained}</p>
      </footer>
      <p className="sr-only" aria-live="polite">{announcement}</p>
      {draft && <TripEditor trip={draft} districtId={district.id} vehicles={vehicles} markets={markets} routes={routes}
        language={language} t={t} format={format} preview={preview} change={setDraft} close={closeEditor} />}
    </article>
  )
}
