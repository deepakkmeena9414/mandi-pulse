import './MarketMap.css'
import { Sep, SeparatedText } from './Sep'
import { useEffect, useRef } from 'react'
import type { CSSProperties } from 'react'
import { Leaf, MapPin } from 'lucide-react'
import type { Coordinates, District, GeographyAttribution, Language, Market, Quote } from '../lib/contracts'
import type { Messages } from '../i18n/en'
import type { Formatters } from '../lib/format'
import type { TripEstimate } from '../lib/trip'
import { fill } from '../i18n/fill'
import { bearingDistance, projectMarket, referenceRings } from '../lib/schematic'

export interface MapMarket { market: Market; price: number; winner: boolean; net: boolean; oneWayKm?: number; carryDate?: string }

function MapCredit({ attribution }: { attribution: GeographyAttribution }) {
  return <a className="map-attribution" href={attribution.url} target="_blank" rel="noreferrer" lang="en">
    {attribution.text}<Sep />{attribution.licence}</a>
}

const width = 360
const height = 450
const centre = width / 2
const verticalOffset = (height - width) / 2

function mapPins(markets: MapMarket[], districts: readonly District[], origin: Coordinates | null, dense: boolean) {
  const locations = origin ? markets.flatMap((entry, index) => {
    const destination = entry.market.gate ?? districts.find(({ id }) => id === entry.market.displayDistrictId)?.anchor
    return destination ? [{ ...entry, number: index + 1, ...bearingDistance(origin, destination) }] : []
  }) : []
  const [innerKm, outerKm] = referenceRings(Math.max(
    ...locations.map(({ distanceKm }) => distanceKm), ...markets.map(({ oneWayKm }) => oneWayKm ?? 0),
  ))
  const pixelsPerKm = 134 / outerKm
  const boxes: { x: number; y: number }[] = []
  // Keep each numbered touch target clear at 320 px and leave the origin visible.
  const slots = [45, 135, 225, 315].flatMap((x) =>
    [42, 115, 188, 262, 335, 408].flatMap((y) =>
      Math.hypot(x - centre, y - height / 2) >= 62 ? [{ x, y }] : []))
  const pins = locations.map((entry) => {
    const point = projectMarket(entry, pixelsPerKm, centre)
    const { x } = point
    const y = point.y + verticalOffset
    if (dense) {
      slots.sort((a, b) => Math.hypot(a.x - x, a.y - y) - Math.hypot(b.x - x, b.y - y))
      const slot = slots.shift()!
      return { ...entry, x, y, labelX: slot.x, labelY: slot.y }
    }
    const labelX = Math.min(280, Math.max(80, x))
    const separation = 75
    const offsets = [0, -1, 1, -2, 2, -3, 3]
    const candidates = offsets.map((offset) => Math.max(38, Math.min(height - 38, y - 36 + offset * separation)))
    const labelY = candidates.find((candidate) =>
      boxes.every((box) => Math.abs(box.x - labelX) >= 163 || Math.abs(box.y - candidate) >= separation))
      ?? candidates.reduce((best, candidate) => {
        const clearance = (target: number) => Math.min(...boxes.map((box) => Math.hypot(box.x - labelX, box.y - target)))
        return clearance(candidate) > clearance(best) ? candidate : best
      })
    boxes.push({ x: labelX, y: labelY })
    return { ...entry, x, y, labelX, labelY }
  })
  return { pins, pixelsPerKm, innerKm, outerKm }
}

export function ComparisonMap({ ranked, localMarkets, winner, lookup, unranked, ...props }:
  Omit<Parameters<typeof MarketMap>[0], 'markets'> & {
    ranked: readonly TripEstimate[]
    localMarkets: ReadonlyMap<string, Market>
    winner?: string
    lookup: ReadonlyMap<string, Quote>
    unranked: readonly Quote[]
  }) {
  const markets: MapMarket[] = ranked.slice(0, 12).flatMap((estimate) => {
    const market = localMarkets.get(estimate.mandiId)
    return market ? [{ market, price: estimate.netPerQuintal, winner: estimate.mandiId === winner, net: true,
      oneWayKm: estimate.oneWayKm, carryDate: lookup.get(market.id)?.arrivalDate }] : []
  })
  for (const quote of unranked.slice(0, 12 - markets.length)) {
    const market = localMarkets.get(quote.marketId)
    if (market) markets.push({ market, price: quote.modal, winner: false, net: false, carryDate: quote.arrivalDate })
  }
  return <MarketMap {...props} markets={markets} />
}

export function MarketMap({ district, districts, markets, language, format, t, cropName, freshness, arrivalDate, attribution }: {
  district: District; districts: readonly District[]; markets: MapMarket[]; language: Language; format: Formatters
  t: Messages; cropName: string; freshness: string; arrivalDate?: string; attribution?: GeographyAttribution | null
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [])
  const dense = markets.length > 5
  const { pins, pixelsPerKm, innerKm, outerKm } = mapPins(markets, districts, district.anchor, dense)
  const priceMode = markets.some(({ net }) => net)
    ? markets.every(({ net }) => net) ? t.afterCosts : t.mapMixedPrices : t.modal
  return <section className="map-screen">
    <header className="screen-heading map-heading">
      <div><p className="eyebrow">{pins.length > 0 && fill(t.mapRange, { inner: format.number(innerKm), outer: format.number(outerKm) })}</p><h1 tabIndex={-1} ref={heading}>{t.mapTitle}</h1></div>
    </header>
    <div className="context-chips">
      <span className="chip"><Leaf size={17} aria-hidden="true" /><span><SeparatedText text={cropName} /></span></span>
      <span className="chip">{priceMode}</span>
      <a className="chip" href="#/health"><span>{freshness}{arrivalDate && <><Sep /><time dateTime={arrivalDate}>{format.shortDate(arrivalDate)}</time></>}</span></a>
    </div>
    {pins.length > 0 ? <figure className="schematic-map">
      <div className="map-canvas">
        <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true" className="map-svg">
          <g className="map-fields"><rect x="20" y="24" width="90" height="65" rx="12" /><rect x="225" y="320" width="100" height="67" rx="12" /><rect x="40" y="347" width="68" height="53" rx="12" /></g>
          <path className="map-river" d="M-10 198C70 158 140 284 232 224S362 178 372 188" />
          <g className="map-roads"><path d="M34 450L110 302 180 225 263 104 331 16M-10 260L180 225 370 270M110 302L320 360" /></g>
          {[outerKm, innerKm].map((km) => <g key={km}>
            <circle className="map-ring" cx={centre} cy={height / 2} r={km * pixelsPerKm} />
            <text className="map-ring-label" x={centre} y={height / 2 - km * pixelsPerKm - 6} textAnchor="middle">{format.number(km)} {t.km}</text>
          </g>)}
          {pins.map(({ market, x, y, labelX, labelY }) => <g key={market.id}>
            <line className="pin-leader" x1={x} y1={y} x2={labelX} y2={labelY} />
            <circle className="pin-anchor" cx={x} cy={y} r="4" />
          </g>)}
          <circle className="map-origin-ring" cx={centre} cy={height / 2} r="16" />
          <circle className="map-origin" cx={centre} cy={height / 2} r="8" />
        </svg>
        {pins.map(({ market, price, winner, net, labelX, labelY, number, carryDate }, index) =>
          <a key={market.id} className="map-pin" data-winner={winner} data-numbered={dense} href={`#/mandi/${market.id}?from=map`}
            style={{ '--pin-x': `${labelX / width * 100}%`, '--pin-y': `${labelY / height * 100}%`, '--delay': `${index * 120}ms` } as CSSProperties}
            aria-label={`${dense ? `${format.number(number)}. ` : ''}${market.names[language]} ${format.rupees(price)}, ${net ? t.net : t.modal}${t.unitQ}${carryDate ? `, ${t.stale} ${format.shortDate(carryDate)}` : ''}`}>
            {dense ? <span aria-hidden="true">{format.number(number)}</span>
              : <><span>{winner && <span aria-hidden="true">★ </span>}{market.names[language]}</span> <strong>{format.rupees(price)}</strong>
                {carryDate && <span>{t.stale}<Sep /><time dateTime={carryDate}>{format.shortDate(carryDate)}</time></span>}</>}
          </a>,
        )}
      </div>
      {dense && <ol className="map-legend" role="list" aria-label={t.mapLegend}>
        {pins.map(({ market, number }) => <li key={market.id}>
          <a href={`#/mandi/${market.id}?from=map`}>
            <strong>{format.number(number)}</strong><span>{market.names[language]}</span>
          </a>
        </li>)}
      </ol>}
      <figcaption className="map-caption meta"><MapPin size={16} aria-hidden="true" />{district.names[language]}<Sep /><SeparatedText text={t.mapSchematic} />
        {attribution && <MapCredit attribution={attribution} />}
        <p>{t.mapDistanceNote}</p><p>{t.mapAnchorNote}</p>{pins.length < markets.length && <p>{t.mapMissingPins}</p>}
      </figcaption>
    </figure> : <p className="notice">{t.mapNoAnchor}</p>}
  </section>
}

/** The same geographic anchors as the full map, in a quiet desktop preview. */
export function CompactMap({ district, districts, markets, t, attribution }: {
  district: District; districts: readonly District[]; markets: MapMarket[]; t: Pick<Messages, 'mapTab'>
  attribution?: GeographyAttribution | null
}) {
  const { pins } = mapPins(markets, districts, district.anchor, false)
  return pins.length ? <><a className="compact-map-link" href="#/map">
    <svg viewBox="30 58 300 334" aria-hidden="true">
      <path className="map-river" d="M-10 198C70 158 140 284 232 224S362 178 372 188" />
      <g className="map-roads"><path d="M34 450L110 302 180 225 263 104 331 16M-10 260L180 225 370 270M110 302L320 360" /></g>
      <circle className="map-ring" cx={centre} cy={height / 2} r="134" />
      <circle className="map-origin" cx={centre} cy={height / 2} r="8" />
      {pins.map(({ market, x, y, winner }) => <circle key={market.id} className={winner ? 'map-origin' : 'pin-anchor'} cx={x} cy={y} r="7" />)}
    </svg>
    <span>{t.mapTab}</span>
  </a>{attribution && <MapCredit attribution={attribution} />}</> : null
}
