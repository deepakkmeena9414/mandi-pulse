import { useEffect, useState } from 'react'
import type { HistoryDay, Market, V2Observation } from '../lib/contracts'
import type { V2Comparison } from '../lib/published-v2'
import { loadV2Details } from '../lib/v2-reader'
import HistoryChart from './HistoryChart'
import { DetailSheet } from './DetailSheet'
import { ObservationDate } from './NationalDated'
import type { DatedProps } from './NationalDated'
import type { Messages } from '../i18n/en'
import type { TripEstimate } from '../lib/trip'

export default function NationalMandi({ comparison, row, market, format, t, close, name, distance, origin, estimate, nearest, load, feeUnknown, exampleRate }: DatedProps & {
  t: Messages
  comparison: V2Comparison
  row: V2Observation
  market: Market
  close: () => void
  name: string
  distance: string
  origin?: string
  estimate?: TripEstimate
  nearest?: string
  load: string
  feeUnknown: boolean
  exampleRate?: string
}) {
  const [history, setHistory] = useState<HistoryDay[] | 'error'>()
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!attempt) return
    let active = true
    const { entry, state, cropId, quoteShard } = comparison
    void loadV2Details().then((reader) => reader.loadHistory(entry, state, cropId, market.id, row, quoteShard))
      .then((days) => { if (active) setHistory(days) }, () => { if (active) setHistory('error') })
    return () => { active = false }
  }, [attempt, comparison, market.id, row])
  return <DetailSheet catalogueTitle title={name} onClose={close} t={t}>
    <section className="national stack compact">
      <p>{row.variety} · {row.grade}</p>
      <dl className="metrics-grid national-price-range">
        <div><dt>{t.minimumPrice}</dt><dd>{format.rupees(row.min)}{t.unitQ}</dd></div>
        <div><dt>{t.modal}</dt><dd>{format.rupees(row.modal)}{t.unitQ}</dd></div>
        <div><dt>{t.maximumPrice}</dt><dd>{format.rupees(row.max)}{t.unitQ}</dd></div>
      </dl>
      <ObservationDate {...{ row, format, t }} />
      <p>{distance}{origin && <> · {origin}</>}</p>
      <p>{t.load} · {load}</p>
      <p>{t.baseline} · {nearest ?? t.unknown}</p>
      {feeUnknown && <p>{t.nationalFeeUnknown}</p>}
      {estimate && exampleRate && <p>{exampleRate}</p>}
      {estimate && <dl className="metrics-grid">
        <div><dt>{t.transport} · {format.number(estimate.oneWayKm * 2)} {t.km}</dt><dd>{format.rupees(estimate.freightPerQuintal)}{t.unitQ}</dd></div>
        <div><dt>{t.feeOnGross}</dt><dd>{format.rupees(estimate.feePerQuintal)}{t.unitQ}</dd></div>
        <div><dt>{t.net}</dt><dd>{format.rupees(estimate.netPerQuintal)}{t.unitQ}</dd></div>
      </dl>}
      {!attempt && <button className="button" onClick={() => setAttempt(1)}>{t.recentPrices}</button>}
      {attempt > 0 && !history && <p role="status">{t.loading}</p>}
      {history === 'error' && <div role="alert"><p>{t.errorBody}</p>
        <button className="button" onClick={() => { setHistory(undefined); setAttempt(attempt + 1) }}>{t.retry}</button></div>}
      {Array.isArray(history) && (history.length ? <>
        <HistoryChart days={history} {...{ format, t }} />
        <ul className="stack compact" role="list">{history.map(({ date, modal }) =>
        <li key={date}><time dateTime={date}>{format.shortDate(date)}</time> · {modal === null ? t.noQuotes : format.rupees(modal) + t.unitQ}</li>)}</ul></>
        : <p>{t.noQuotes}</p>)}
    </section>
  </DetailSheet>
}
