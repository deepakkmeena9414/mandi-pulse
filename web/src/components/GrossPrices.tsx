import { useEffect, useRef, useState } from 'react'
import type { Language, V2GrossIndex } from '../lib/contracts'
import { loadV2Reader } from '../lib/v2-reader'
import type { V2Entry } from '../lib/published-v2'
import { CoverageDate, ObservationDate } from './NationalDated'
import type { DatedProps } from './NationalDated'
import { NationalChoices } from './NationalChoices'

type Reader = typeof import('../lib/published-v2')
type GrossPart = NonNullable<Awaited<ReturnType<Reader['loadGross']>>>
type Result = { entry: V2Entry; index?: V2GrossIndex | null; part?: GrossPart | null; saved?: boolean }

function grossRoute(stateId?: string, cropId?: string, partId?: string) {
  return '#/reported' + [stateId, cropId, partId].filter(Boolean).map((id) => '/' + id).join('')
}

export default function GrossPrices({ route, entry, language, offline, currentDate, format, t, back }: DatedProps & {
  route: string
  entry?: V2Entry
  language: Language
  offline: boolean
  currentDate: string
  back: () => void
}) {
  const [, stateId, cropId, partId] = /^#\/reported(?:\/([a-z0-9_-]+)(?:\/([a-z0-9_-]+)(?:\/([a-z0-9_-]+))?)?)?$/.exec(route) ?? []
  const [load, setLoad] = useState<{ key: string; value: Result | 'error' }>()
  const [attempt, setAttempt] = useState(0)
  const key = `${route}/${attempt}`
  const value = load?.key === key ? load.value : undefined
  const result = value === 'error' ? undefined : value
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (document.scrollingElement) document.scrollingElement.scrollTop = 0
    heading.current?.focus({ preventScroll: true })
  }, [route])
  useEffect(() => {
    let active = true
    const save = (value: Result | 'error') => { if (active) setLoad({ key, value }) }
    void loadV2Reader().then(async (reader) => {
      async function fromCache() {
        if (!stateId || !cropId) return false
        const cached = await reader.loadSavedGross(stateId, cropId, partId)
        if (!cached) return false
        save({ entry: cached.entry, part: cached, saved: true,
          index: await reader.loadGrossIndex(cached.entry, stateId).catch(() => null) })
        return true
      }
      if (offline && await fromCache()) return
      try {
        const current = entry ?? await reader.loadEntry()
        if (!active) return
        if (!stateId) { save({ entry: current }); return }
        const index = await reader.loadGrossIndex(current, stateId)
        if (!active) return
        const part = cropId && index ? await reader.loadGross(current, stateId, cropId, partId) : undefined
        save({ entry: current, index, part })
      } catch {
        if (!(await fromCache())) save('error')
      }
    }).catch(() => save('error'))
    return () => { active = false }
  }, [key, stateId, cropId, partId, entry, offline])

  const states = result?.entry.catalogue.states.filter(({ hasGross }) => hasGross) ?? []
  const state = states.find(({ id }) => id === stateId)
  const crop = result?.index?.crops.find(({ id }) => id === cropId)
  const parts = crop?.parts ?? []
  const part = result?.part
  return <section className="national national-gross national-area stack">
    <header className="national-heading">
      <h1 ref={heading} tabIndex={-1}>{t.reportedPrices}</h1>
      {state && <p>{state.names[language]}{crop && <> · {crop.names[language]}</>}</p>}
      {(result?.entry ?? entry) && <CoverageDate entry={(result?.entry ?? entry)!} {...{ currentDate, format, t }}
        saved={offline || result?.saved} />}
    </header>
    <div className="national-actions">
      <button className="button" onClick={() => {
        if (cropId) window.location.hash = grossRoute(stateId)
        else if (stateId) window.location.hash = grossRoute()
        else back()
      }}>{stateId ? t.back : t.reportedBack}</button>
      {stateId && <button className="button" onClick={back}>{t.reportedBack}</button>}
    </div>
    {value === 'error' ? <section className="state-panel" role="alert">
      <h2>{t.error}</h2><p>{offline ? t.noSavedPrices : t.errorBody}</p>
      <button className="button" onClick={() => setAttempt(attempt + 1)}>{t.retry}</button>
    </section> : !result ? <div className="skeleton" role="status" aria-busy="true"><span className="sr-only">{t.loading}</span></div>
      : !stateId ? <NationalChoices key="states" choices={states.map(({ id, names, sourceLabels }) => ({ id, names, aliases: sourceLabels }))}
        {...{ t, format, language }} limit={36} searchLabel={t.searchStates} choose={(id) => { window.location.hash = grossRoute(id) }} />
      : !result.index && !part ? <p className="state-panel">{t.noStateReports}</p>
      : !cropId && result.index ? <NationalChoices key={stateId} choices={result.index.crops.map((item) => ({
        ...item, aliases: [item.sourceLabel],
      }))} {...{ t, format, language }} categories searchLabel={t.searchCrop} choose={(id) => { window.location.hash = grossRoute(stateId, id) }} />
      : part ? <>
        {part.observations.map((row) => {
          const market = part.document.markets.find(({ id }) => id === row.marketId)!
          return <article className="state-panel" key={JSON.stringify([row.marketId, row.variety, row.grade])}>
            <h2>{market.names[language]}</h2>
            <p>{market.districtId === null ? t.grossUnknown : t.grossOnly}</p>
            {market.channel !== 'wholesale' && <p>{market.channel === 'other' ? t.retailMarket : t.unverifiedMarket}</p>}
            <p>{row.variety} · {row.grade}</p>
            <p className="amount">{format.rupees(row.modal)}{t.unitQ}</p>
            <ObservationDate {...{ row, format, t }} />
          </article>
        })}
        {parts.length > 1 && <label className="national-field">{t.reportedPages}<select value={part.document.partId}
          onChange={({ target }) => { window.location.hash = grossRoute(stateId, cropId, target.value) }}>
          {parts.map(({ id }, index) => <option key={id} value={id}>{format.number(index + 1)}</option>)}
        </select></label>}
      </> : <p className="state-panel">{t.noQuotes}</p>}
  </section>
}
