import './Receipt.css'
import { Sep } from './Sep'
import { useId, useState } from 'react'
import type { ReactNode } from 'react'
import { ChevronDown, ReceiptText } from 'lucide-react'
import { fill } from '../i18n/fill'
import type { Messages } from '../i18n/en'
import type { Formatters } from '../lib/format'
import type { TripEstimate } from '../lib/trip'

export function Receipt({ estimate, market, modal, baseline, baselineEstimate, load, vehicle, winner, exampleFee, priceDate, baselineDate, threshold, format, t }: {
  estimate: TripEstimate; market: string; modal: number; baseline?: string; baselineEstimate?: TripEstimate
  load: string; vehicle?: string; winner: boolean; exampleFee: boolean; threshold?: string; format: Formatters; t: Messages
  priceDate?: ReactNode; baselineDate?: ReactNode
}) {
  const [open, setOpen] = useState(true)
  const body = useId()
  const total = format.rupees(estimate.netPerTrip, 0)
  const distance = (km: number) => `${format.number(km)} ${t.km}`
  return <section className="receipt" data-open={open}>
    <h2><button type="button" className="receipt-toggle" aria-controls={body} aria-expanded={open} onClick={() => setOpen(!open)}>
      <span className="receipt-icon"><ReceiptText size={21} aria-hidden="true" /></span>
      <span>{t.receipt}</span>
      <strong>{fill(t.inHand, { amount: total })}</strong><ChevronDown size={17} className="receipt-chevron" aria-hidden="true" />
    </button></h2>
    <div id={body} className="receipt-fold" aria-hidden={!open}>
      <div><div className="receipt-body">
        <dl>
          <div><dt>{fill(t.marketPrice, { market })}{priceDate && <><Sep />{priceDate}</>}</dt><dd>{format.rupees(modal)}{t.unitQ}</dd></div>
          <div className="receipt-deduction">
            <dt>{t.transport}<Sep />{vehicle && <>{vehicle}<Sep /></>}{fill(t.roundTripKm, { distance: format.number(estimate.oneWayKm * 2) })}</dt>
            <dd>− {format.rupees(estimate.freightPerQuintal)}{t.unitQ}</dd>
          </div>
          <div className="receipt-deduction"><dt>{exampleFee ? t.exampleFee : t.fee}</dt><dd>− {format.rupees(estimate.feePerQuintal)}{t.unitQ}</dd></div>
          <div className="receipt-total"><dt>{fill(t.inHandLoad, { load })}</dt><dd>{total}</dd></div>
        </dl>
        {baseline && baselineEstimate && baselineEstimate.mandiId !== estimate.mandiId && <div className="receipt-compare">
          <div data-highlight={winner}><p>{market}<Sep />{distance(estimate.oneWayKm)}{priceDate && <><Sep />{priceDate}</>}</p><strong>{total}</strong></div>
          <div><p>{baseline}<Sep />{distance(baselineEstimate.oneWayKm)}{baselineDate && <><Sep />{baselineDate}</>}</p><strong>{format.rupees(baselineEstimate.netPerTrip, 0)}</strong></div>
        </div>}
        {threshold && <p className="receipt-notes meta">{threshold}</p>}
      </div></div>
    </div>
  </section>
}
