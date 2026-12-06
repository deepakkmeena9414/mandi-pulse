import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Language, Market, Route, Vehicle } from '../lib/contracts'
import type { TripSettings } from '../lib/settings'
import type { Messages } from '../i18n/en'
import type { Formatters } from '../lib/format'
import { exampleFreightRate } from '../lib/example-costs'
import { DetailSheet } from './DetailSheet'

export default function NationalTrip({ trip, districtId, vehicles, markets, routes, language, format, t, change, save, close, preview }: {
  trip: TripSettings
  districtId: string
  vehicles: readonly Vehicle[]
  markets: readonly Market[]
  routes: readonly Route[]
  language: Language
  format: Formatters
  t: Messages
  change: (trip: TripSettings) => void
  save: (trip: TripSettings) => void
  close: () => void
  preview: string
}) {
  const [vehicleId, setVehicleId] = useState(trip.vehicleId)
  const vehicle = vehicles.find(({ id }) => id === vehicleId)
  function readTrip(form: HTMLFormElement): TripSettings {
    const fields = new FormData(form)
    function read(field: string) {
      const value = fields.get(field)
      return typeof value === 'string' && value !== '' ? Number(value) : undefined
    }
    const overrides = Object.fromEntries(markets.flatMap(({ id }) => {
      const oneWayKm = read(`km-${id}`)
      const feePct = read(`fee-${id}`)
      return oneWayKm === undefined && feePct === undefined ? [] : [[id, { oneWayKm, feePct }]]
    }))
    const rate = read('rate')
    const rates = { ...trip.rates }
    if (vehicleId) {
      if (rate === undefined) delete rates[vehicleId]
      else rates[vehicleId] = rate
    }
    return { ...trip, vehicleId, rates, loadQuintals: read('load') ?? trip.loadQuintals,
      minimumGainPerTrip: read('minimum') ?? trip.minimumGainPerTrip,
      overridesByDistrict: { ...trip.overridesByDistrict, [districtId]: { ...Object.fromEntries(
        Object.entries(trip.overridesByDistrict[districtId] ?? {}).filter(([id]) => !markets.some((market) => market.id === id)),
      ), ...overrides } } }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    save(readTrip(event.currentTarget))
  }
  const defaultRate = vehicle?.ratePerVehicleKm ?? (vehicle ? exampleFreightRate(vehicle.id) : null)
  const published = (value: number | null | undefined, label: string) => value == null ? label : format.number(value)
  return <DetailSheet title={t.edit} onClose={close} t={t}>
    <form className="national stack compact" onSubmit={submit} onInput={(event) => {
      if (event.target instanceof HTMLInputElement &&
        [...event.currentTarget.querySelectorAll('input')].every(({ validity }) => validity.valid)) {
        change(readTrip(event.currentTarget))
      }
    }}>
      <label className="national-field">{t.vehicle}
        <select value={vehicleId} onChange={({ target }) => {
          setVehicleId(target.value)
          change({ ...trip, vehicleId: target.value })
        }}>
          {vehicles.map(({ id, names }) => <option key={id} value={id}>{names[language]}</option>)}
        </select>
      </label>
      <label className="national-field">{t.rateUnit}<input key={vehicleId} name="rate" type="number" min="0" step="any"
        defaultValue={trip.rates[vehicleId]} placeholder={published(defaultRate, t.unknown)} /></label>
      <p className="meta">{t.rateNote}</p>
      <label className="national-field">{t.quintals}<input required name="load" type="number" min="0.001" step="any"
        defaultValue={trip.loadQuintals} /></label>
      <label className="national-field">{t.minimum}<input required name="minimum" type="number" min="0" step="any"
        defaultValue={trip.minimumGainPerTrip} /></label>
      {markets.length > 0 && <details className="national-receipt">
        <summary>{t.perMandi}</summary>
        <div className="stack compact">{markets.map((market) => {
          const { id, names, feePct } = market
          const override = trip.overridesByDistrict[districtId]?.[id]
          const route = routes.find(({ marketId }) => marketId === id)
          return <fieldset key={id} className="state-panel stack compact">
            <legend>{names[language]}</legend>
            <label className="national-field">{t.oneWayKm}<input name={`km-${id}`} type="number" min="0" step="any"
              defaultValue={override?.oneWayKm} placeholder={published(route?.oneWayKm, t.enterDistance)} /></label>
            <label className="national-field">{t.feePct}<input name={`fee-${id}`} type="number" min="0" max="100" step="any"
              defaultValue={override?.feePct} placeholder={published(feePct, t.nationalFeeUnknown)} /></label>
            {feePct === null && override?.feePct === undefined && <p>{t.nationalFeeUnknown}</p>}
          </fieldset>
        })}</div>
      </details>}
      <p className="meta">{preview}</p>
      <div className="national-actions">
        <button className="button primary" type="submit">{t.save}</button>
        <button className="button" type="button" onClick={close}>{t.cancel}</button>
      </div>
    </form>
  </DetailSheet>
}
