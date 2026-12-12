import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Language, V2GrossIndex } from '../lib/contracts'
import { loadV2Comparison, loadV2Details } from '../lib/v2-reader'
import type { V2Entry } from '../lib/published-v2'
import { CoverageDate, ObservationDate } from './NationalDated'
import type { DatedProps } from './NationalDated'
import type { Messages } from '../i18n/en'
import { SeparatedText, TextSep } from './Sep'
import { NationalChoices } from './NationalChoices'

type Reader = typeof import('../lib/published-v2')
type GrossPart = NonNullable<Awaited<ReturnType<Reader['loadGross']>>>
type Result = { entry: V2Entry; index?: V2GrossIndex | null; part?: GrossPart | null; saved?: boolean; retry?: boolean }
type Directory = Awaited<ReturnType<Reader['listSavedGross']>>

function grossRoute(stateId?: string, cropId?: string, partId?: string) {
  return '#/reported' + [stateId, cropId, partId].filter(Boolean).map((id) => '/' + id).join('')
}

export default function GrossPrices({ route, entry, saved, language, offline, currentDate, format, t, back }: DatedProps & {
  t: Messages
  route: string
  entry?: V2Entry
  saved?: boolean
  language: Language
  offline: boolean
  currentDate: string
  back: () => void
}) {
  const [, stateId, cropId, partId] = /^#\/reported(?:\/([a-z0-9_-]+)(?:\/([a-z0-9_-]+)(?:\/([a-z0-9_-]+))?)?)?$/.exec(route) ?? []
  const [load, setLoad] = useState<{ route: string; value: Result | Directory | 'error' }>()
  const [attempt, setAttempt] = useState(0)
  const value = load?.route === route ? load.value : undefined
  const directory = Array.isArray(value) ? value : undefined
  const result = value === 'error' || Array.isArray(value) ? undefined : value
  const dated = directory ? undefined : result?.entry ?? (offline ? undefined : entry)
  const latest = useRef<{ from?: V2Entry; entry: V2Entry; saved?: boolean }>(undefined)
  const lastGood = useRef<{ route: string; result: Result }>(undefined)
  const fallbackCrop = useRef<{ route: string; entry: V2Entry; attempt: number }>(undefined)
  const needsCheck = useRef(offline)
  const checkedAttempt = useRef(0)
  const retryRoute = useRef<string>(undefined)
  const heading = useRef<HTMLHeadingElement>(null)
  const focused = useRef<HTMLElement>(null)
  useEffect(() => {
    if (document.scrollingElement) document.scrollingElement.scrollTop = 0
    heading.current?.focus({ preventScroll: true })
  }, [route])
  useLayoutEffect(() => {
    if (!focused.current || focused.current.isConnected) return
    focused.current = null
    if (document.activeElement === document.body) heading.current?.focus()
  }, [value])
  useEffect(() => {
    let active = true
    if (offline) needsCheck.current = true
    const fallback = cropId && fallbackCrop.current?.route === grossRoute(stateId, cropId) ? fallbackCrop.current : undefined
    fallbackCrop.current = fallback
    const save = (value: Result | Directory | 'error') => { if (active) setLoad({ route, value }) }
    void Promise.all([loadV2Comparison(), loadV2Details()]).then(async ([comparison, reader]) => {
      if (!active) return
      function show(result: Result) {
        if (!active) return
        // The saved crop can reopen from its own cache. Keep the fallback index for Back.
        if (!fallback || !result.saved) lastGood.current = { route, result }
        save(result)
      }
      async function fromCache(retry = false) {
        if (!active) return false
        let result = lastGood.current?.route === route ? lastGood.current.result : undefined
        if (!result && stateId && cropId) {
          const cached = await reader.loadSavedGross(stateId, cropId, partId)
          if (cached) result = { entry: cached.entry, part: cached, index: cached.index }
        }
        if (!active || !result) return false
        show({ ...result, saved: true, retry })
        return true
      }
      const previous = latest.current?.from === entry ? latest.current : undefined
      let current = previous?.entry ?? entry
      if (offline && !cropId) {
        const directory = await reader.listSavedGross()
        if (directory.some(({ state }) => !stateId || state.id === stateId) || !current) {
          save(directory)
          return
        }
      }
      if (offline && await fromCache()) return
      async function select(current: V2Entry, saved?: boolean, retry?: boolean) {
        if (!active) return
        if (!stateId) { show({ entry: current, saved, retry }); return }
        const index = await reader.loadGrossIndex(current, stateId)
        if (!active) return
        const part = cropId && index ? await reader.loadGross(current, stateId, cropId, partId) : undefined
        show({ entry: current, index, part, saved, retry })
      }
      let cached = offline || (previous?.saved ?? saved)
      const retryRequested = attempt !== checkedAttempt.current
      try {
        if (fallback && (offline || !needsCheck.current) && fallback.attempt === attempt) {
          await select(fallback.entry, true)
          return
        }
        if (!offline && (!current || needsCheck.current || !previous && saved || retryRequested)) {
          const refreshed = await comparison.loadEntry().catch(() => undefined)
          cached = !refreshed
          current = refreshed ?? current
          if (active) {
            if (refreshed) {
              checkedAttempt.current = attempt
              fallbackCrop.current = undefined
            }
            needsCheck.current = false
            if (current) latest.current = { from: entry, entry: current, saved: cached }
          }
        }
        if (!current) { if (!(await fromCache(!offline))) save('error'); return }
        try {
          await select(current, cached, retryRequested && retryRoute.current === route && cached)
        } catch (error) {
          if (!active || offline || cached || !(error instanceof comparison.V2LoadError) || error.code !== 'retired') throw error
          const successor = await comparison.loadEntry()
          if (active) latest.current = { from: entry, entry: successor }
          await select(successor, false)
        }
      } catch {
        if (active && !(await fromCache(!offline))) save('error')
      }
    }).catch(() => save('error'))
    return () => { active = false }
  }, [route, attempt, stateId, cropId, partId, entry, saved, offline])

  function retry() {
    retryRoute.current = route
    setAttempt(attempt + 1)
  }

  const states = directory
    ? [...new Map(directory.map(({ state }) => [state.id, state])).values()]
    : result?.entry.catalogue.states.filter(({ hasGross }) => hasGross) ?? []
  const state = states.find(({ id }) => id === stateId)
  const crop = result?.index?.crops.find(({ id }) => id === cropId)
  const parts = crop?.parts ?? []
  const part = result?.part
  return <section className="national national-gross national-area stack"
    onFocus={({ target }) => { focused.current = target }}>
    <header className="national-heading">
      <h1 ref={heading} tabIndex={-1}>{t.reportedPrices}</h1>
      {state && <p>{state.names[language]}{crop && <><TextSep />{crop.names[language]}</>}</p>}
      {dated && <CoverageDate entry={dated} {...{ currentDate, format, t }}
        saved={offline || (result?.saved ?? saved)} />}
    </header>
    <div className="national-actions">
      <button className="button" onClick={() => {
        if (cropId) window.location.hash = grossRoute(stateId)
        else if (stateId) window.location.hash = grossRoute()
        else back()
      }}>{stateId ? t.back : t.reportedBack}</button>
      {stateId && <button className="button" onClick={back}>{t.reportedBack}</button>}
    </div>
    {result?.retry && <div className="notice" role="status">
      <p>{t.updateFailed}</p>
      <button className="button" onClick={retry}>{t.retry}</button>
    </div>}
    {value === 'error' ? <section className="state-panel" role="alert">
      <h2>{t.error}</h2><p>{offline ? t.noSavedPrices : t.errorBody}</p>
      <button className="button" onClick={retry}>{t.retry}</button>
    </section> : directory && !directory.length ? <p className="state-panel" role="status">{t.noSavedPrices}</p>
      : !value ? <div className="skeleton" role="status" aria-busy="true"><span className="sr-only">{t.loading}</span></div>
      : !stateId ? <NationalChoices key="states" choices={states.map(({ id, names, sourceLabels }) => ({ id, names, aliases: sourceLabels }))}
        {...{ t, format, language }} limit={36} releaseId={result?.entry.pointer.releaseId}
        searchLabel={t.searchStates} choose={(id) => { window.location.hash = grossRoute(id) }} />
      : directory ? <NationalChoices key={stateId} choices={directory.filter(({ state }) => state.id === stateId)
        .map(({ crop }) => ({ ...crop, aliases: [crop.sourceLabel] }))}
        {...{ t, format, language }} categories searchLabel={t.searchCrop} choose={(id) => {
          const cached = directory.find(({ state, crop }) => state.id === stateId && crop.id === id)
          window.location.hash = grossRoute(stateId, id, cached?.partId)
        }} />
      : !result?.index && !part ? <p className="state-panel">{t.noStateReports}</p>
      : !cropId && result?.index ? <NationalChoices key={stateId} choices={result.index.crops.map((item) => ({
        ...item, aliases: [item.sourceLabel],
      }))} {...{ t, format, language }} categories releaseId={result.entry.pointer.releaseId}
        searchLabel={t.searchCrop} choose={(id) => {
          const route = grossRoute(stateId, id)
          fallbackCrop.current = result.saved && result.retry ? { route, entry: result.entry, attempt } : undefined
          window.location.hash = route
        }} />
      : part ? <>
        {part.observations.map((row) => {
          const market = part.document.markets.find(({ id }) => id === row.marketId)!
          return <article className="state-panel" key={JSON.stringify([row.marketId, row.variety, row.grade])}>
            <h2>{market.names[language]}</h2>
            <p><SeparatedText literal text={market.districtId === null ? t.grossUnknown : t.grossOnly} /></p>
            {market.channel !== 'wholesale' && <p><SeparatedText literal text={market.channel === 'other' ? t.retailMarket : t.unverifiedMarket} /></p>}
            <p><SeparatedText literal text={`${row.variety} · ${row.grade}`} /></p>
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
