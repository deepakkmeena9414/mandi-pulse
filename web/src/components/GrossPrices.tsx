/**
 * The directory uses the latest validated catalogue. Crop and page links carry the
 * displayed index's release, including a dated fallback, without replacing that catalogue.
 * If a crop download fails, reopen the last validated saved copy with its own dates.
 * Check the pointer when entering without a live entry, reconnecting, or retrying.
 * A retired shard uses that same check once unless a failed follow-up paused checks.
 * Saved pages use the immutable release, state, crop and part path. Cold-entry aliases
 * locate saved results. Page-selector navigation keeps its source release and index
 * until a replacement page loads, including through reconnect and download failure.
 * Retry is consumed on success. A failed Retry allows one check on later navigation
 * outside the dated crop, then waits for a new Retry or reconnect.
 */
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Language, V2GrossIndex } from '../lib/contracts'
import { loadV2Comparison, loadV2Details } from '../lib/v2-reader'
import { verificationOrder } from '../lib/v2-comparison'
import type { V2Entry } from '../lib/published-v2'
import { CoverageDate, ObservationDate } from './NationalDated'
import type { DatedProps } from './NationalDated'
import type { Messages } from '../i18n/en'
import { fill } from '../i18n/fill'
import { SeparatedText, TextSep } from './Sep'
import { NationalChoices } from './NationalChoices'

type Reader = typeof import('../lib/published-v2')
type GrossPart = NonNullable<Awaited<ReturnType<Reader['loadGross']>>>
type Result = {
  entry: V2Entry
  index?: V2GrossIndex | null
  part?: GrossPart | null
  saved?: boolean
  retry?: boolean
  unavailable?: boolean
}
type Remembered = { route: string; result: Result }
type CropScope = { route: string; entry: V2Entry; index: V2GrossIndex; saved?: boolean; scopedPage: boolean }
type RetryCheck = { route: string; kind: 'explicit' | 'follow-up' | 'paused' }
type Directory = Awaited<ReturnType<Reader['listSavedGross']>>

function savedCropChoices(crops: Directory, language: Language, format: DatedProps['format'], t: Messages) {
  // Compare the labels a farmer sees. Different captures can round to the same minute.
  const counts = new Map<string, number>()
  const labels = crops.map(({ crop, entry }) => {
    const capture = format.timestamp(entry.pointer.fetchedAt)
    const label = crop.names[language] + capture
    const copy = (counts.get(label) ?? 0) + 1
    counts.set(label, copy)
    return { capture, label, copy }
  })
  return crops.map(({ crop, key, partId }, i) => {
    const { capture, label, copy } = labels[i]!
    let note = `${t.capture} · ${capture} IST`
    if (counts.get(label)! > 1) {
      const page = partId ? crop.parts.findIndex(({ id }) => id === partId) + 1 : 1
      note += ' · ' + fill(t.savedPriceCopy, { copy: format.number(copy), page: format.number(page) })
    }
    return { ...crop, id: key, aliases: [crop.sourceLabel], note }
  })
}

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
  const [load, setLoad] = useState<{
    route: string; value: Result | Directory | 'error'; directoryEntry?: V2Entry
  }>()
  const [attempt, setAttempt] = useState(0)
  const value = load?.route === route ? load.value : undefined
  const directory = Array.isArray(value) ? value : undefined
  const result = value === 'error' || Array.isArray(value) ? undefined : value
  const dated = directory ? load?.directoryEntry : result?.entry ?? (offline ? undefined : entry)
  const superseded = result && verificationOrder(entry) > verificationOrder(result.entry) &&
    result.entry.pointer.releaseId !== entry?.pointer.releaseId
  const latest = useRef<{ from?: V2Entry; entry?: V2Entry; saved: boolean }>(undefined)
  const lastGood = useRef<{ index?: Remembered; other?: Remembered }>({})
  const cropScope = useRef<CropScope>(undefined)
  const needsCheck = useRef(offline)
  const retryCheck = useRef<RetryCheck>(undefined)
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
    const scope = cropId && cropScope.current?.route === grossRoute(stateId, cropId) ? cropScope.current : undefined
    const pageScope = scope?.scopedPage ? scope : undefined
    cropScope.current = scope
    const slot = stateId && !cropId ? 'index' : 'other'
    const save = (value: Result | Directory | 'error', directoryEntry?: V2Entry) => {
      if (active) setLoad({ route, value, directoryEntry })
    }
    void Promise.all([loadV2Comparison(), loadV2Details()]).then(async ([comparison, reader]) => {
      if (!active) return
      function show(result: Result) {
        if (!active) return
        lastGood.current[slot] = { route, result }
        save(result)
      }
      async function fromCache(retry = false) {
        const stored = lastGood.current[slot]
        let result = stored?.route === route && (!cropId || stored.result.part) &&
          (!pageScope || stored.result.entry.pointer.releaseId === pageScope.entry.pointer.releaseId)
          ? stored.result : undefined
        if (!result && stateId && cropId) {
          const cached = retry && !pageScope && partId === undefined
            ? await reader.loadLastSavedGross(stateId, cropId)
            : await reader.loadSavedGross(stateId, cropId, partId, pageScope)
          if (cached) result = { entry: cached.entry, part: cached, index: cached.index }
        }
        if (!active || !result) return false
        show({ ...result, saved: true, retry })
        return true
      }
      function showUnavailablePage(retry = false) {
        if (!pageScope) return false
        save({ entry: pageScope.entry, index: pageScope.index, saved: true, unavailable: true, retry })
        return true
      }
      async function recover() {
        if (!(await fromCache(!offline)) && !showUnavailablePage(!offline)) save('error')
      }
      // The parent can finish an older cache write after our own reconnect check.
      const previous = latest.current?.from === entry || verificationOrder(latest.current?.entry) > verificationOrder(entry)
        ? latest.current : undefined
      const catalogueEntry = previous?.entry ?? entry
      // Only a dated fallback is pinned. A live crop follows the newest verified catalogue.
      let current = scope?.saved ? scope.entry : catalogueEntry ?? scope?.entry
      if (offline && !cropId) {
        const directory = await reader.listSavedGross()
        if (!stateId || directory.some(({ state }) => state.id === stateId) || !current) {
          // Keep the direct directory's own check date, never a comparison's date.
          save(directory, !directory.length && !entry ? current : undefined)
          return
        }
      }
      if (offline && (await fromCache() || showUnavailablePage())) return

      const requested = retryCheck.current
      let checked = false
      async function checkLatest() {
        checked = true
        const refreshed = await comparison.loadEntry().catch(() => undefined)
        if (active) {
          needsCheck.current = false
          latest.current = { from: entry, entry: refreshed ?? catalogueEntry, saved: !refreshed }
          if (retryCheck.current === requested) {
            retryCheck.current = refreshed || !requested ? undefined
              : { route: requested.route, kind: requested.kind === 'explicit' ? 'follow-up' : 'paused' }
          }
        }
        return refreshed
      }
      async function select(current: V2Entry, saved: boolean, retry = false) {
        if (!active) return
        const index = stateId ? await reader.loadGrossIndex(current, stateId) : undefined
        if (!active) return
        const crop = index?.crops.find(({ id }) => id === cropId)
        const obsolete = !saved && partId && crop && !crop.parts.some(({ id }) => id === partId)
        const part = stateId && cropId && crop
          ? await reader.loadGross(current, stateId, cropId, obsolete ? undefined : partId) : undefined
        if (!active) return
        // A validated catalogue or index can remove coverage. Only a failed read needs recovery.
        if (scope) cropScope.current = part && index ? { ...scope, entry: current, index, saved } : undefined
        show({ entry: current, index, part, saved, retry })
        if (obsolete && part) window.location.replace(grossRoute(stateId, cropId))
      }

      let cached = offline || Boolean(scope?.saved ?? previous?.saved ?? saved)
      const followUp = requested?.kind === 'follow-up' && requested.route !== route && !scope?.saved
      const paused = requested?.kind === 'paused'
      try {
        if (!offline && (needsCheck.current || !paused && !previous && (!entry || saved) && !scope?.saved ||
            requested?.kind === 'explicit' || followUp)) {
          const refreshed = await checkLatest()
          current = refreshed ?? current
          cached = !refreshed
        }
        if (!current) { await recover(); return }
        try {
          await select(current, cached, cached && requested?.route === route)
        } catch (error) {
          if (!active || offline || retryCheck.current?.kind === 'paused' || (checked && cached) ||
              !(error instanceof comparison.V2LoadError) || error.code !== 'retired') throw error
          const refreshed = await checkLatest()
          if (!refreshed) throw error
          await select(refreshed, false)
        }
      } catch {
        if (active) await recover()
      }
    }).catch(() => save('error'))
    return () => { active = false }
  }, [route, attempt, stateId, cropId, partId, entry, saved, offline])

  function retry() {
    retryCheck.current = { route, kind: 'explicit' }
    setAttempt(attempt + 1)
  }

  function openCrop(cropId: string, partId?: string, scopedPage = false) {
    cropScope.current = result?.index
      ? { route: grossRoute(stateId, cropId), entry: result.entry, index: result.index, saved: result.saved, scopedPage }
      : undefined
    window.location.hash = grossRoute(stateId, cropId, partId)
  }

  const savedStates = new Map<string, Directory[number]['state']>()
  for (const { state } of directory ?? []) {
    if (!savedStates.has(state.id)) savedStates.set(state.id, state)
  }
  const states = directory
    ? [...savedStates.values()]
    : result?.entry.catalogue.states.filter(({ hasGross }) => hasGross) ?? []
  const savedCrops = directory?.filter(({ state }) => state.id === stateId)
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
        saved={offline || superseded || (result?.saved ?? saved)} />}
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
      : savedCrops ? <NationalChoices key={stateId} choices={savedCropChoices(savedCrops, language, format, t)}
        {...{ t, format, language }} categories searchLabel={t.searchCrop} choose={(id) => {
          const { entry, index, crop, partId } = savedCrops.find(({ key }) => key === id)!
          cropScope.current = { route: grossRoute(stateId, crop.id), entry, index, saved: true, scopedPage: true }
          window.location.hash = grossRoute(stateId, crop.id, partId)
        }} />
      : !result?.index && !part ? <p className="state-panel">{t.noStateReports}</p>
      : !cropId && result?.index ? <NationalChoices key={stateId} choices={result.index.crops.map((item) => ({
        ...item, aliases: [item.sourceLabel],
      }))} {...{ t, format, language }} categories releaseId={result.entry.pointer.releaseId}
        searchLabel={t.searchCrop} choose={openCrop} />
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
      </> : <p className="state-panel" role={result?.unavailable ? 'status' : undefined}>
        {result?.unavailable ? (offline ? t.savedPageUnavailable : t.errorBody) : t.noQuotes}
      </p>}
    {(part || result?.unavailable) && cropId && parts.length > 1 && <label className="national-field">{t.reportedPages}
      <select value={part?.document.partId ?? partId} onChange={({ target }) => openCrop(cropId, target.value, true)}>
        {parts.map(({ id }, index) => <option key={id} value={id}>{format.number(index + 1)}</option>)}
      </select>
    </label>}
  </section>
}
