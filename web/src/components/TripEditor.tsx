import './TripEditor.css'
import { Sep, SeparatedText } from './Sep'
import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import type { Language, Market, Route, Vehicle } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import type { MarketOverride, TripSettings } from '../lib/settings'
import { isInRange } from '../lib/trip'
import type { Messages } from '../i18n/en'
import { distanceLabel } from '../lib/distance-label'
import { exampleFeePct, exampleFreightRate } from '../lib/example-costs'

interface Props {
  trip: TripSettings
  districtId: string
  vehicles: readonly Vehicle[]
  markets: readonly Market[]
  routes: readonly Route[]
  exampleDistanceIds: ReadonlySet<string>
  language: Language
  t: Messages
  format: Formatters
  preview: string
  change: (trip: TripSettings) => void
  close: (save: boolean) => void
}

export function TripEditor({ trip, districtId, vehicles, markets, routes, exampleDistanceIds, language, t, format, preview, change, close }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [fields, setFields] = useState<Record<string, {
    text: string; invalid: boolean; labelKey: keyof Messages; marketId?: string
  }>>({})
  const invalidFields = Object.entries(fields).filter(([, field]) => field.invalid)
  const invalid = invalidFields.length > 0
  const vehicle = vehicles.find(({ id }) => id === trip.vehicleId)
  const defaultRate = vehicle ? vehicle.ratePerVehicleKm ?? exampleFreightRate(vehicle.id) : null

  useEffect(() => { dialog.current?.showModal() }, [])

  function clearField(id: string) {
    setFields((previous) => {
      const next = { ...previous }
      delete next[id]
      return next
    })
  }

  function field(id: string, labelKey: keyof Messages, value: number | null, min: number, max: number,
    update: (number: number) => void, reset?: () => void, defaultValue?: number | null, marketId?: string, defaultLabel?: string) {
    const current = fields[id]
    const label = labelKey === 'rate' ? `${t.rate} (${t.rateUnit})` : t[labelKey]
    return (
      <div className="field">
        <label htmlFor={id}>{label}</label>
        <div className="field-controls">
          <input id={id} inputMode="decimal" autoComplete="off" value={current?.text ?? value ?? ''}
            aria-invalid={current?.invalid || undefined} aria-describedby={`${id}-hint`}
            onChange={({ target }) => {
              const text = target.value
              const decimal = text.trim().replace(/[०-९]/g, (digit) => String(digit.charCodeAt(0) - '०'.charCodeAt(0)))
              const number = /^(?:\d+(?:\.\d*)?|\.\d+)$/.test(decimal) ? Number(decimal) : NaN
              const valid = isInRange(number, min, max) && (id !== 'load' || number > 0)
              setFields((previous) => ({ ...previous, [id]: { text, invalid: !valid, labelKey, marketId } }))
              if (valid) update(number)
            }} />
          {reset && <button type="button" className="button" aria-label={`${t.reset}, ${label}`}
            onClick={() => { clearField(id); reset() }}>{t.reset}</button>}
        </div>
        <small id={`${id}-hint`} className="meta">
          {current?.invalid ? t.invalidInput
            : reset ? <>{t.defaultValue}<Sep />{defaultValue == null ? defaultLabel ?? t.unknown : <>
              {format.number(defaultValue)}{defaultLabel && <><Sep /><SeparatedText text={defaultLabel} /></>}</>}</>
            : id === 'load' ? t.unitExplained : ''}
        </small>
      </div>
    )
  }

  function focusField(id: string) {
    const input = dialog.current?.ownerDocument.getElementById(id)
    const details = input?.closest('details')
    if (details) details.open = true
    input?.focus()
  }

  function setRate(rate?: number) {
    if (!vehicle) return
    const rates = { ...trip.rates }
    if (rate === undefined) delete rates[vehicle.id]
    else rates[vehicle.id] = rate
    change({ ...trip, rates })
  }

  function setMarket(marketId: string, key: keyof MarketOverride, value?: number) {
    const current = trip.overridesByDistrict[districtId] ?? {}
    const override = { ...current[marketId] }
    if (value === undefined) delete override[key]
    else override[key] = value
    const district = { ...current, [marketId]: override }
    if (Object.keys(override).length === 0) delete district[marketId]
    change({ ...trip, overridesByDistrict: { ...trip.overridesByDistrict, [districtId]: district } })
  }

  return (
    <dialog className="editor" ref={dialog} aria-labelledby="trip-heading"
      onCancel={(event) => { event.preventDefault(); close(false) }}>
      <form onSubmit={(event) => { event.preventDefault(); if (!invalid) close(true) }}>
        <div className="editor-header">
          <h2 id="trip-heading">{t.trip}</h2>
          <button type="button" className="icon-button" aria-label={t.close} onClick={() => close(false)}>
            <X size={20} aria-hidden="true" />
          </button>
        </div>
        <div className="editor-body stack">
          <div className="field">
            <label htmlFor="vehicle">{t.vehicle}</label>
            <select id="vehicle" value={trip.vehicleId} onChange={({ target }) => {
              clearField('rate')
              change({ ...trip, vehicleId: target.value })
            }}>
              {vehicles.map(({ id, names }) => <option key={id} value={id}>{names[language]}</option>)}
            </select>
          </div>
          <div className="editor-grid">
            {field('load', 'load', trip.loadQuintals, 0, Infinity, (loadQuintals) => change({ ...trip, loadQuintals }))}
            {field('minimum', 'minimum', trip.minimumGainPerTrip, 0, Infinity,
              (minimumGainPerTrip) => change({ ...trip, minimumGainPerTrip }))}
          </div>
          {vehicle && <>
            {field('rate', 'rate', trip.rates[vehicle.id] ?? defaultRate, 0, Infinity,
              setRate, setRate, defaultRate, undefined,
              defaultRate !== null && (vehicle.ratePerVehicleKm === null || vehicle.source === 'illustrative') ? t.sampleCost : undefined)}
            <p className="meta">{vehicle.asOf && <>{format.date(vehicle.asOf)}<Sep /></>}{t.rateNote}</p>
          </>}
          <details className="market-editor">
            <summary>{t.perMandi}</summary>
            {markets.map((market) => {
              const route = routes.find(({ marketId }) => marketId === market.id)
              const exampleDistance = exampleDistanceIds.has(market.id)
              const override = trip.overridesByDistrict[districtId]?.[market.id]
              const defaultDistanceLabel = distanceLabel(route, undefined, exampleDistance, t)
              const defaultFee = market.feePct ?? exampleFeePct
              return (
                <fieldset className="market-fields" key={market.id}>
                  <legend>{market.names[language]}</legend>
                  {field(`km-${market.id}`, 'oneWayKm', override?.oneWayKm ?? route?.oneWayKm ?? null, 0, Infinity,
                    (value) => setMarket(market.id, 'oneWayKm', value), () => setMarket(market.id, 'oneWayKm'), route?.oneWayKm, market.id, defaultDistanceLabel)}
                  {field(`fee-${market.id}`, 'feePct', override?.feePct ?? defaultFee, 0, 100,
                    (value) => setMarket(market.id, 'feePct', value), () => setMarket(market.id, 'feePct'), defaultFee, market.id,
                    market.feePct === null ? t.exampleFee : undefined)}
                  <p className="meta">{override?.oneWayKm === undefined && route?.oneWayKm != null &&
                    <>{exampleDistance ? t.exampleOrigin : t.origin}<Sep /></>}
                    <SeparatedText text={override?.oneWayKm === undefined ? defaultDistanceLabel : t.manual} /></p>
                  {market.feeAsOf && <p className="meta">{t.fee}<Sep />{market.feeSource === 'illustrative' && <>{t.sampleCost}<Sep /></>}{format.date(market.feeAsOf)}</p>}
                </fieldset>
              )
            })}
          </details>
        </div>
        <div className="editor-footer">
          <div className="preview">
            <p className="eyebrow">{t.preview}</p>
            <p><SeparatedText text={preview} /></p>
            <div role="status">
              {invalid && <>
                <p className="meta">{t.pending}</p>
                <ul className="invalid-fields">
                  {invalidFields.map(([id, { labelKey, marketId }]) => {
                    const market = markets.find(({ id }) => id === marketId)
                    return <li key={id}><button type="button" className="button" onClick={() => focusField(id)}>
                      {market && <>{market.names[language]}<Sep /></>}{t[labelKey]}
                    </button></li>
                  })}
                </ul>
              </>}
            </div>
          </div>
          <div className="actions">
            <button type="button" className="button" onClick={() => close(false)}>{t.cancel}</button>
            <button type="submit" className="button primary" disabled={invalid}>{t.save}</button>
          </div>
        </div>
      </form>
    </dialog>
  )
}
