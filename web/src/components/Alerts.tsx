import { Sep, SeparatedText } from './Sep'
import { useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import type { Formatters } from '../lib/format'
import type { Settings, TripSettings } from '../lib/settings'
import type { Messages } from '../i18n/en'
import { fill } from '../i18n/fill'

const sliderMin = 500
const sliderMax = 5000

export interface AlertPreview {
  market: string
  crop: string
  gain: number
  baseline: string
  load: string
  date: string
  exceedsMinimumGain: boolean
}

export function Alerts({ settings, format, t, change, preview, zeroGain, confirmed, canConfirm, exampleCosts, selected = false, previewStatus, retryPreview }: {
  settings: Settings; format: Formatters; t: Messages; preview?: AlertPreview; zeroGain?: boolean
  confirmed?: boolean; canConfirm?: boolean; exampleCosts?: boolean; selected?: boolean
  previewStatus?: string; retryPreview?: () => void
  change: (trip: TripSettings, whenPays: boolean) => void
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [])
  const { alertWhenPays, trip } = settings
  const threshold = trip.minimumGainPerTrip
  const eligibility = fill(t.alertEligibility, { minimum: format.rupees(threshold) })
  const previewText = preview && confirmed ? fill(t.alertPreview, {
    market: preview.market, crop: preview.crop, gain: format.rupees(preview.gain, 0), baseline: preview.baseline, load: preview.load,
  }) : previewStatus ?? (selected ? confirmed
    ? zeroGain ? fill(t.alertZeroGain, { gain: format.rupees(0) }) : t.alertNoCurrentGain
    : eligibility : t.alertSetup)
  const [range] = useState(() => ({
    min: Math.min(sliderMin, threshold), max: Math.max(sliderMax, threshold),
  }))
  return <section className="alert-screen stack">
    <header className="screen-heading"><h1 tabIndex={-1} ref={heading}>{t.alertTitle}</h1></header>
    <div className="alert-panel alert-switch">
      <div><h2 id="alert-only">{t.alertOnly}</h2><p className="meta">{t.alertOnlyHelp}</p></div>
      <button className="switch" type="button" role="switch" aria-checked={alertWhenPays} aria-labelledby="alert-only"
        onClick={() => change(trip, !alertWhenPays)}><span aria-hidden="true" /></button>
    </div>
    <div className="alert-panel">
      <label htmlFor="alert-threshold" className="meta">{t.alertMinimum}</label>
      <output className="alert-amount" htmlFor="alert-threshold">{format.rupees(threshold)}</output>
      <input id="alert-threshold" className="threshold-slider" type="range" min={range.min} max={range.max} step="any" value={threshold}
        aria-valuetext={format.rupees(threshold, 2)}
        style={{ '--range-fill': `${(threshold - range.min) / (range.max - range.min) * 100}%` } as CSSProperties}
        onChange={(event) => {
          const value = event.currentTarget.valueAsNumber
          change({ ...trip, minimumGainPerTrip: value < Number.MAX_SAFE_INTEGER / 100 ? Math.round(value * 100) / 100 : value }, alertWhenPays)
        }} />
      <div className="slider-labels meta"><span>{format.rupees(range.min)}</span><span>{format.rupees(range.max)}</span></div>
    </div>
    <h2 className="alert-preview-title">{t.alertExample}</h2>
    <div className="alert-preview">
      <b>{t.brand}</b>
      <p role={previewStatus ? 'status' : undefined}><SeparatedText text={previewText} /></p>
      {retryPreview && <button className="button" onClick={retryPreview}>{t.retry}</button>}
      {preview && confirmed && alertWhenPays && !preview.exceedsMinimumGain && <p className="meta" role="status">
        {fill(t.alertBelowMinimum, { minimum: format.rupees(threshold, 2) })}
      </p>}
      {(preview || zeroGain) && confirmed && exampleCosts && <p className="meta">{t.exampleEstimate}</p>}
      {preview && confirmed && <p className="meta"><SeparatedText text={t.governmentSource} /><Sep /><time dateTime={preview.date}>{format.shortDate(preview.date)}</time></p>}
      {canConfirm && !confirmed && <a className="button soft" href="#/confirm-lot">{t.alertConfirmLot}</a>}
    </div>
    <p className="alert-coming"><span><SeparatedText text={t.alertSoon} /></span></p>
    <p className="meta">{t.alertNotSent}</p>
  </section>
}
