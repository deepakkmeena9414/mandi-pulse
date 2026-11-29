import { Sep, SeparatedText } from './Sep'
import { useEffect, useRef } from 'react'
import type { CSSProperties } from 'react'
import { Leaf, MapPin } from 'lucide-react'
import type { Coordinates, District, Language, Market } from '../lib/contracts'
import type { Messages } from '../i18n/en'
import type { Formatters } from '../lib/format'
import { bearingDistance, projectMarket } from '../lib/schematic'

export interface MapMarket { market: Market; price: number; winner: boolean; net: boolean }

const width = 360
const height = 450
const centre = width / 2
const verticalOffset = (height - width) / 2

function mapPins(markets: MapMarket[], districts: readonly District[], origin: Coordinates | null) {
  if (!origin) return { pins: [], pixelsPerKm: 4.5 }
  const locations = markets.flatMap((entry) => {
    const destination = entry.market.gate ?? districts.find(({ id }) => id === entry.market.displayDistrictId)?.anchor
    return destination ? [{ ...entry, ...bearingDistance(origin, destination) }] : []
  })
  const pixelsPerKm = 134 / Math.max(30, ...locations.map(({ distanceKm }) => distanceKm))
  const boxes: { x: number; y: number }[] = []
  const pins = locations.map((entry) => {
    const point = projectMarket(entry, pixelsPerKm, centre)
    const { x } = point
    const y = point.y + verticalOffset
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
  return { pins, pixelsPerKm }
}

export function MarketMap({ district, districts, markets, language, format, t, cropName, freshness, arrivalDate, changeLanguage }: {
  district: District; districts: readonly District[]; markets: MapMarket[]; language: Language; format: Formatters
  t: Messages; cropName: string; freshness: string; arrivalDate: string; changeLanguage: () => void
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [])
  const { pins, pixelsPerKm } = mapPins(markets, districts, district.anchor)
  return <section className="map-screen">
    <header className="screen-heading map-heading">
      <div><p className="eyebrow">{t.mapRange}</p><h1 tabIndex={-1} ref={heading}>{t.mapTitle}</h1></div>
      <button className="icon-button" aria-label={`${t.languageGlyph}, ${t.language}`} onClick={changeLanguage}>{t.languageGlyph}</button>
    </header>
    <div className="context-chips">
      <span className="chip"><Leaf size={17} aria-hidden="true" />{cropName}</span>
      <span className="chip">{markets.length > 0 && markets.every(({ net }) => net) ? t.afterCosts : t.modal}</span>
      <a className="chip" href="#/health"><span>{freshness}<Sep /><time dateTime={arrivalDate}>{format.shortDate(arrivalDate)}</time></span></a>
    </div>
    {district.anchor ? <figure className="schematic-map">
      <div className="map-canvas">
        <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true" className="map-svg">
          <g className="map-fields"><rect x="20" y="24" width="90" height="65" rx="12" /><rect x="225" y="320" width="100" height="67" rx="12" /><rect x="40" y="347" width="68" height="53" rx="12" /></g>
          <path className="map-river" d="M-10 198C70 158 140 284 232 224S362 178 372 188" />
          <g className="map-roads"><path d="M34 450L110 302 180 225 263 104 331 16M-10 260L180 225 370 270M110 302L320 360" /></g>
          {[30, 15].map((km) => <g key={km}>
            <circle className="map-ring" cx={centre} cy={height / 2} r={km * pixelsPerKm} />
            <text className="map-ring-label" x={centre + km * pixelsPerKm * .63} y={height / 2 - km * pixelsPerKm * .68}>{format.number(km)} {t.km}</text>
          </g>)}
          {pins.map(({ market, x, y, labelX, labelY }) => <g key={market.id}>
            <line className="pin-leader" x1={x} y1={y} x2={labelX} y2={labelY} />
            <circle className="pin-anchor" cx={x} cy={y} r="4" />
          </g>)}
          <circle className="map-origin-ring" cx={centre} cy={height / 2} r="16" />
          <circle className="map-origin" cx={centre} cy={height / 2} r="8" />
        </svg>
        {pins.map(({ market, price, winner, net, labelX, labelY }, index) =>
          <a key={market.id} className="map-pin" data-winner={winner} href={`#/mandi/${market.id}?from=map`}
            style={{ '--pin-x': `${labelX / width * 100}%`, '--pin-y': `${labelY / height * 100}%`, '--delay': `${index * 120}ms` } as CSSProperties}
            aria-label={`${market.names[language]} ${format.rupees(price)}, ${net ? t.net : t.modal}${t.unitQ}`}>
            <span>{winner && <span aria-hidden="true">★ </span>}{market.names[language]}</span> <strong>{format.rupees(price)}</strong>
          </a>,
        )}
      </div>
      <figcaption className="map-caption meta"><MapPin size={16} aria-hidden="true" />{district.names[language]}<Sep /><SeparatedText text={t.mapSchematic} />
        <p>{t.mapAnchorNote}</p>{pins.length < markets.length && <p>{t.mapMissingPins}</p>}
      </figcaption>
    </figure> : <p className="notice">{t.mapNoAnchor}</p>}
  </section>
}
