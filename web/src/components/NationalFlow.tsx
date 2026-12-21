import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ComparisonMessages as Messages } from '../i18n/en-comparison'
import { fill } from '../i18n/fill'
import type { Formatters } from '../lib/format'
import type { Manifest, V2District, V2State } from '../lib/contracts'
import { loadV2Comparison } from '../lib/v2-reader'
import { verificationOrder } from '../lib/v2-comparison'
import type { V2Entry, V2Selection, V2SelectionSnapshot } from '../lib/published-v2'
import type { DistrictChoice, DistrictSuggestion, LocationFailure, LocationFix } from '../lib/resolve-district'
import type { Settings } from '../lib/settings'
import { ScreenCopy } from '../i18n/ScreenCopy'
import { CoverageDate } from './NationalDated'
import { NationalChoices, popularCrops } from './NationalChoices'
import { asManifest, restoredStateId } from '../lib/national-manifest'
import { NationalToday } from './NationalToday'
import type { Exclusions } from './NationalExclusions'
import './National.css'

const GrossPrices = lazy(() => import('./GrossPrices'))
const NationalHealth = lazy(() => import('./NationalHealth'))
const NationalExclusions = lazy(() => import('./NationalExclusions'))

type Reader = Awaited<ReturnType<typeof loadV2Comparison>>
type Picker = Awaited<ReturnType<Reader['openPicker']>>
type Step = 'state' | 'district' | 'crop' | 'coverage' | 'suggestions' | 'today'

export type NationalProps = {
  settings: Settings
  update: (patch: Partial<Settings>) => void
  route: string
  offline: boolean
  now: number
  currentDate: string
  format: Formatters
  t: Messages
  onManifest: (value: Manifest) => void
}

type DisplayedRelease = Readonly<{
  entry: V2Entry
  saved: boolean
  state?: V2State
  district?: V2District
  exclusions?: Exclusions
  location?: DistrictSuggestion
  // A comparison can be parked while browsing another area. Returning restores its entire release.
  comparison?: V2SelectionSnapshot
}>

function initialSelection(settings: Settings) {
  const { districtId, cropId } = settings
  return { stateId: restoredStateId(districtId, settings.stateId), districtId, cropId }
}

function selectionIds({ comparison: { state, district, cropId } }: V2SelectionSnapshot): V2Selection {
  return { stateId: state.stateId, districtId: district.districtId, cropId }
}

export default function NationalFlow(props: NationalProps) {
  const { settings, update, route, offline, currentDate, format, t, onManifest } = props
  const { language } = settings
  const [step, setStep] = useState<Step>('state')
  const [display, setDisplay] = useState<DisplayedRelease>()
  const displayed = useRef<DisplayedRelease>(undefined)
  // Back to saved may restore an older entry while its reconnect write is still pending.
  const newestVerification = useRef<V2Entry>(undefined)
  // Async location and detail reads see the new release as soon as it is queued for display.
  const publish = useCallback((next: DisplayedRelease) => {
    for (const entry of [next.entry, next.comparison?.comparison.entry]) {
      if (verificationOrder(entry) > verificationOrder(newestVerification.current)) newestVerification.current = entry
    }
    displayed.current = next
    setDisplay(next)
  }, [])
  const { entry, saved, state, district, comparison: snapshot, exclusions, location } = display ?? {}
  const [busy, setBusy] = useState(!route.startsWith('#/reported') && route !== '#/health')
  const [failed, setFailed] = useState<{ nearby?: string }>()
  const [recovery, setRecovery] = useState<ReturnType<typeof initialSelection>>()
  const [locating, setLocating] = useState(false)
  const [showExclusions, setShowExclusions] = useState(false)
  const active = useRef(0)
  const areaCheck = useRef<{ token: number; pending: Promise<Picker | undefined> }>(undefined)
  const comparisonRefresh = useRef<Promise<void>>(undefined)
  const locationRequest = useRef(0)
  const locationFix = useRef<LocationFix | null>(null)
  const retry = useRef<() => void>(undefined)
  const readerRequest = useRef<Promise<Reader> | undefined>(undefined)
  const heading = useRef<HTMLHeadingElement>(null)
  const locationRetry = useRef<HTMLButtonElement>(null)
  const exclusionsTrigger = useRef<HTMLButtonElement>(null)
  const focusReplacement = useRef<{ from: HTMLElement; to: () => HTMLElement | null }>(undefined)
  const offlinePreviously = useRef(offline)
  const pickerCache = useRef<Picker>(undefined)
  const [refreshing, setRefreshing] = useState(false)
  const hasEntered = useRef(false)
  const gross = route.startsWith('#/reported')
  const health = route === '#/health'

  useLayoutEffect(() => {
    const focus = focusReplacement.current
    if (!focus || focus.from.isConnected) return
    focusReplacement.current = undefined
    if (document.activeElement === document.body) focus.to()?.focus()
  })

  function move(next: Step) {
    locationRequest.current++
    locationFix.current = null
    setLocating(false)
    const current = displayed.current
    if (current?.location) publish({ ...current, location: undefined })
    setStep(next)
  }

  useEffect(() => {
    if (gross || health || busy) return
    if (document.scrollingElement) document.scrollingElement.scrollTop = 0
    if (step !== 'today') heading.current?.focus({ preventScroll: true })
  }, [step, busy, gross, health])

  useEffect(() => {
    if (gross || health) {
      locationRequest.current++
      locationFix.current = null
      setLocating(false)
    }
  }, [gross, health])

  useEffect(() => () => {
    active.current++
    comparisonRefresh.current = undefined
    locationRequest.current++
    locationFix.current = null
    hasEntered.current = false
  }, [])

  const read = () => readerRequest.current ??= loadV2Comparison()

  async function open(seed?: V2Entry) {
    const cached = pickerCache.current
    if (seed && cached?.entry.pointer === seed.pointer && !cached.sessionFailed) return cached
    const reader = await read()
    const picker = await reader.openPicker(seed)
    pickerCache.current = picker
    return picker
  }

  useEffect(() => {
    if (entry) onManifest(asManifest(entry))
  }, [entry, onManifest])

  const updateExclusions = useCallback((entry: V2Entry, state: V2State, exclusions: Exclusions) => {
    const current = displayed.current
    if (current?.entry === entry && current.state === state) publish({ ...current, exclusions })
  }, [publish])

  function run(action: (token: number) => Promise<void>, background = false, nearby?: string) {
    const token = ++active.current
    retry.current = () => run(action, background, nearby)
    if (!background) {
      setBusy(true)
      setLocating(false)
    }
    setFailed(undefined)
    void action(token).catch(() => {
      if (token !== active.current) return
      setFailed({ nearby })
    }).finally(() => {
      if (areaCheck.current?.token === token) areaCheck.current = undefined
      if (token === active.current) setBusy(false)
    })
  }

  function ready(result: V2SelectionSnapshot, save = false, showComparison = true) {
    const { entry, state, district } = result.comparison
    const current = displayed.current
    // A different area can be open while the original comparison finishes checking.
    if (!showComparison && current && current.district !== current.comparison?.comparison.district) {
      publish({ ...current, comparison: result })
    } else publish({
      entry, saved: result.saved, state, district, comparison: result,
      location: current?.entry.pointer.releaseId === entry.pointer.releaseId ? current.location : undefined,
      exclusions: current?.state?.releaseId === state.releaseId && current.state.stateId === state.stateId
        ? current.exclusions : undefined,
    })
    if (showComparison) {
      setRecovery(undefined)
      move('today')
    }
    if (save && !result.saved) {
      update({ ...selectionIds(result), nationalLanguageChosen: true })
      if (showComparison && window.location.hash === '#/onboarding') window.location.hash = '#/'
    }
  }

  function select(value: V2Selection, nearby = false) {
    move(step)
    run(async (token) => {
      const current = snapshot?.comparison
      if (offline && snapshot && current?.state.stateId === value.stateId &&
          current.district.districtId === value.districtId && current.cropId === value.cropId) {
        ready({ ...snapshot, saved: true })
        return
      }
      await confirm(await open(entry), value, token, !nearby)
    }, false, nearby ? value.districtId : undefined)
  }

  async function confirm(picker: Picker, value: V2Selection, token: number, reuse = true,
    area: Pick<DisplayedRelease, 'state' | 'district'> | undefined = displayed.current) {
    if (token !== active.current) return
    try {
      const current = displayed.current
      const result = await picker.confirm(value,
        reuse && !offline && !current?.saved && !refreshing && picker.entry.pointer === current?.entry.pointer,
        () => token === active.current, area)
      if (token !== active.current) return
      if ('area' in result) {
        const { step, ...area } = result.area
        const parked = displayed.current?.comparison
        publish({ ...area, saved: false, comparison: parked?.comparison.entry.pointer.releaseId === area.entry.pointer.releaseId
          ? parked : parked && { ...parked, saved: true } })
        setRecovery(value)
        move(step)
      } else {
        // Only a confirmed replacement supersedes the parked selection.
        comparisonRefresh.current = undefined
        setRefreshing(false)
        ready(result, true)
      }
    } catch (error) {
      if (token === active.current) keepSaved()
      throw error
    }
  }

  function keepSaved() {
    const current = displayed.current
    if (!current) return
    publish({ ...current, saved: true,
      comparison: current.comparison && { ...current.comparison, saved: true } })
  }

  async function pickState(picker: Picker, stateId: string, token: number, districtId?: string | null,
    cropId?: string | null) {
    const current = displayed.current
    const known = current && {
      state: current.state?.stateId === stateId ? current.state : current.comparison?.comparison.state,
      district: current.district?.districtId === districtId ? current.district : current.comparison?.comparison.district,
    }
    const { entry, state, district, step } = await picker.loadArea(stateId, districtId, known)
    if (token !== active.current) return
    setShowExclusions(false)
    if (district && cropId && state?.crops.some(({ id }) => id === cropId)) {
      await confirm(picker, { stateId, districtId: district.districtId, cropId }, token, true, { state, district })
    } else {
      const saved = offline || Boolean(current?.saved && current.entry.pointer === entry.pointer)
      publish({ entry, saved, state, district, comparison: displayed.current?.comparison })
      move(step)
    }
  }

  // The flow owns this task. Picker actions may wait for it without owning its lifetime.
  function refreshComparison(selection: V2Selection, reconnect = false) {
    let previous = snapshot
    if (previous) setRefreshing(true)
    const task = read().then(async (reader) => {
      const result = await reader.loadSelection(selection, {
        reconnect, showSaved: (saved) => {
          if (comparisonRefresh.current !== task || previous) return
          previous = saved
          ready(saved)
          setRefreshing(true)
          setBusy(false)
        },
      }).catch((error: unknown) => {
        if (!previous) throw error
        return { ...previous, saved: true,
          error: error instanceof reader.V2LoadError ? error : new reader.V2LoadError('invalid', 'comparison') }
      })
      if (comparisonRefresh.current !== task) return
      let next = result.saved && previous ? { ...previous, saved: true, error: result.error } : result
      const newest = newestVerification.current
      if (!next.saved && newest && verificationOrder(next.comparison.entry) < verificationOrder(newest)) {
        if (next.comparison.entry.pointer.releaseId !== newest.pointer.releaseId) return
        // Duplicate delivery can finish the immutable comparison after a later health check.
        next = { ...next, comparison: { ...next.comparison, entry: newest } }
      }
      const changed = selection.stateId !== settings.stateId || selection.districtId !== settings.districtId ||
        selection.cropId !== settings.cropId
      ready(next, changed && Boolean(reconnect || settings.stateId), !previous)
    }).finally(() => {
      if (comparisonRefresh.current !== task) return
      comparisonRefresh.current = undefined
      setRefreshing(false)
    })
    comparisonRefresh.current = task
    return task
  }

  function start() {
    run(async (token) => {
      const ids = initialSelection(settings)
      const stateId = ids.stateId
      if (stateId && ids.districtId && ids.cropId) {
        try {
          await refreshComparison({ stateId, districtId: ids.districtId, cropId: ids.cropId })
          return
        } catch (error) {
          const reader = await read()
          if (!(error instanceof reader.V2LoadError && error.code === 'scope' &&
            ['states', 'districts', 'comparison'].includes(error.path))) throw error
        }
      }
      if (token !== active.current) return
      const picker = await open()
      if (token !== active.current) return
      if (stateId && picker.entry.catalogue.states.some(({ id }) => id === stateId)) {
        setRecovery(ids.districtId || ids.cropId ? ids : undefined)
        await pickState(picker, stateId, token, ids.districtId, ids.cropId)
      } else {
        setRecovery(stateId || ids.districtId || ids.cropId ? ids : undefined)
        publish({ entry: picker.entry, saved: false })
        move('state')
      }
    })
  }

  // Entry work belongs to this navigation, never to location or render.
  const lifecycle = useRef({ start, refreshComparison, gross, health })
  useEffect(() => { lifecycle.current = { start, refreshComparison, gross, health } })
  useEffect(() => {
    const screen = lifecycle.current
    if (screen.gross || screen.health || hasEntered.current) return
    let active = true
    queueMicrotask(() => {
      if (!active || hasEntered.current) return
      hasEntered.current = true
      screen.start()
    })
    return () => { active = false }
  }, [gross, health, step])

  useEffect(() => {
    const reconnect = offlinePreviously.current && !offline
    offlinePreviously.current = offline
    if (!reconnect || gross || health) return
    if (failed && retry.current) {
      retry.current()
    } else if (snapshot && !busy && step === 'today') {
      void lifecycle.current.refreshComparison(selectionIds(snapshot), true)
    }
  }, [offline, gross, health, step, snapshot, busy, failed])

  function chooseState(stateId: string, districtId?: string) {
    move('state')
    const check = areaCheck.current
    const pending = !offline && check?.token === active.current ? check.pending : undefined
    run(async (token) => {
      if (!offline) await comparisonRefresh.current
      const refreshed = await pending
      if (token !== active.current) return
      if (pending && refreshed?.entry.pointer.releaseId !== displayed.current?.entry.pointer.releaseId) keepSaved()
      const picker = await open(refreshed?.entry ?? displayed.current?.entry)
      if (token !== active.current) return
      await pickState(picker, stateId, token, districtId ?? recovery?.districtId, recovery?.cropId)
    })
  }

  function changeArea() {
    move('state')
    if (route !== '#/') window.location.hash = '#/'
    if (busy) {
      active.current++
      setBusy(false)
    }
    if (offline || comparisonRefresh.current) return
    run(async (token) => {
      const pending = open().catch(() => undefined)
      areaCheck.current = { token, pending }
      const entry = (await pending)?.entry
      const current = displayed.current
      if (token !== active.current || !current) return
      if (!entry) { keepSaved(); return }
      if (entry.pointer.releaseId === current.entry.pointer.releaseId) publish({ ...current, entry, saved: false })
      else publish({ entry, saved: false, comparison: current.comparison && { ...current.comparison, saved: true } })
    }, true)
  }

  function chooseDistrict(districtId: string) {
    if (!state) return
    move('district')
    run(async (token) => {
      if (!offline) await comparisonRefresh.current
      if (token !== active.current) return
      const picker = await open(displayed.current?.entry)
      if (token !== active.current) return
      await pickState(picker, state.stateId, token, districtId, recovery?.cropId)
    })
  }

  function locate() {
    if (locating) return
    const request = ++locationRequest.current
    const isActive = () => locationRequest.current === request
    const show = (value: DistrictSuggestion, source?: V2Entry) => {
      if (!isActive()) return
      locationFix.current = null
      setLocating(false)
      const current = displayed.current
      if (current) publish(source && source.pointer.releaseId !== current.entry.pointer.releaseId
        ? { entry: source, saved: false, comparison: current.comparison, location: value }
        : { ...current, location: value })
      if ('choices' in value) setStep('suggestions')
    }
    const fail = (reason: LocationFailure) => show({ reason })
    setLocating(true)
    if (!navigator.geolocation) {
      fail('locationUnavailable')
      return
    }
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      if (!isActive()) return
      locationFix.current = { longitude: coords.longitude, latitude: coords.latitude, accuracy: coords.accuracy }
      const fix = () => isActive() ? locationFix.current : null
      void import('../lib/national-location').then(({ locateDistrict }) => locateDistrict(() => displayed.current, open, fix))
        .then((match) => { if (match) show(...match) }, () => fail('locationUnavailable'))
    }, ({ code }) => fail(code === 1 ? 'locationDenied' : code === 3 ? 'locationTimeout' : 'locationUnavailable'), { maximumAge: 0, timeout: 8_000, enableHighAccuracy: true })
  }

  const stateInfo = entry?.catalogue.states.find(({ id }) => id === state?.stateId)
  const stateChoices = [...(entry?.catalogue.states ?? [])].sort((a, b) => a.names[language].localeCompare(b.names[language], language))
    .map(({ id, names, sourceLabels }) => ({ id, names, aliases: sourceLabels }))
  const districtChoices = [...(state?.districts ?? [])].sort((a, b) => a.names[language].localeCompare(b.names[language], language))
    .map(({ id, names, searchAliases }) => ({ id, names, aliases: searchAliases }))
  const local = new Set(district?.availability.filter(({ fresh, carried }) => fresh + carried > 0).map(({ cropId }) => cropId))
  const cropChoices = popularCrops(state?.crops ?? [], local).map(({ id, names, category, sourceLabel, searchAliases, reportingMarkets }) => ({
    id, names, category, aliases: [sourceLabel, ...searchAliases], note: local.has(id) ? t.localCrop
      : fill(t.popularCrop, { count: format.number(reportingMarkets) }),
  }))
  const locationButton = <button ref={locationRetry} className="button" aria-disabled={locating} onClick={locate}
    onFocus={({ currentTarget }) => { focusReplacement.current = { from: currentTarget, to: () => heading.current } }}
  >{locating ? t.finding : t.location}</button>
  const homeHash = '#/'
  function openGross(stateId?: string) {
    move(step)
    window.location.hash = stateId ? `#/reported/${stateId}` : '#/reported'
  }

  if (gross || health) return <Suspense fallback={<NationalLoading t={t} />}>
    <ScreenCopy t={t} language={language}>{(t) => gross ? <GrossPrices {...{ route, offline, currentDate, format, t, language, entry, saved }}
      back={() => { window.location.hash = homeHash }} />
      : <NationalHealth {...{ entry, saved, offline, currentDate, format, t, onManifest }} />}</ScreenCopy>
  </Suspense>

  if (step === 'today' && snapshot) return <NationalToday {...props} snapshot={snapshot}
    pending={busy || refreshing}
    missingDistrict={offline && failed?.nearby
      ? snapshot.comparison.state.districts.find(({ id }) => id === failed.nearby)?.names[language] : undefined}
    retry={failed ? retry.current : snapshot.error ? () => void refreshComparison(selectionIds(snapshot), true) : undefined}
    changeArea={changeArea}
    changeCrop={() => {
      move('crop')
      if (route !== homeHash) window.location.hash = homeHash
    }}
    openGross={openGross}
    chooseDistrict={(districtId) => select({ ...selectionIds(snapshot), districtId }, true)}
    selectCrop={(cropId) => select({ ...selectionIds(snapshot), cropId })} />

  const title = step === 'state' ? t.chooseState
    : step === 'district' ? t.chooseDistrict : step === 'crop' ? t.chooseCrop
      : step === 'suggestions' && location && 'choices' in location
        ? location.polygon ? t.locationConfirm : t.locationNearby : stateInfo?.names[language] ?? t.chooseState
  const back = step === 'district' || step === 'coverage' || step === 'suggestions'
    ? () => move('state') : step === 'crop' ? () => move('district') : undefined

  return <section className="national national-area stack">
    <header className="national-heading">
      <h1 className={step === 'coverage' && stateInfo ? "catalogue-heading" : undefined} ref={heading} tabIndex={-1}>{title}</h1>
      {stateInfo && (step === 'district' || step === 'crop') && <p>{stateInfo.names[language]}
        {step === 'crop' && district && <> · {state?.districts.find(({ id }) => id === district.districtId)?.names[language]}</>}</p>}
      {entry && <CoverageDate {...{ entry, currentDate, format, t }} saved={offline || saved} />}
    </header>
    {back && !busy && <div className="national-actions">
      <button className="button" onClick={back}>{step === 'suggestions' ? t.locationManual
        : step === 'coverage' ? t.changeState : t.back}</button>
    </div>}
    {snapshot && <div className="national-actions">
      <button className="button" onClick={() => {
        active.current++
        setBusy(false)
        setFailed(undefined)
        ready(displayed.current?.comparison ?? snapshot)
      }}>{t.backToSaved}</button>
    </div>}
    {offline && step === 'state' && <button className="button" onClick={() => openGross()}>{t.reportedPrices}</button>}
    {saved && <p className="notice" role="status">{t.savedQuotes}</p>}
    {recovery && <p className="notice" role="status">{t.missingSelection}</p>}
    {location && 'reason' in location && <p className="notice" role="status">{t[location.reason]}</p>}
    {failed ? <section className="state-panel" role="alert">
      <h2>{t.error}</h2><p>{offline ? t.noSavedPrices : t.errorBody}</p>
      <button className="button" onClick={() => retry.current?.()}>{t.retry}</button>
    </section> : null}
    {busy ? <NationalLoading t={t} /> : <>
      {step === 'state' && entry && <>
        <div className="national-actions">{locationButton}
          {!offline && entry.catalogue.states.some(({ hasGross }) => hasGross) && <button className="button" onClick={() => openGross()}>{t.reportedPrices}</button>}
        </div>
        <NationalChoices choices={stateChoices} {...{ language, format, t }} searchLabel={t.searchStates} choose={chooseState} limit={36} />
      </>}
      {step === 'district' && state && <>
        <div className="national-actions">{locationButton}</div>
        <NationalChoices key={state.stateId} choices={districtChoices} {...{ language, format, t }}
          releaseId={state.releaseId} searchLabel={t.searchDistrict} choose={chooseDistrict} />
      </>}
      {step === 'suggestions' && (!location || 'reason' in location) && locationButton}
      {step === 'suggestions' && location && 'choices' in location && <ul className="national-options" role="list"
        onFocus={({ target }) => { focusReplacement.current = { from: target, to: () => locationRetry.current } }}>
        {location.choices.map(({ stateId, districtId, names }: DistrictChoice) => <li key={`${stateId}/${districtId}`}>
          <button className="button" onClick={() => chooseState(stateId, districtId)}>
            <span>{names[language]}</span><small>{entry?.catalogue.states.find(({ id }) => id === stateId)?.names[language]}</small>
          </button>
        </li>)}
      </ul>}
      {step === 'coverage' && <section className="state-panel">
        <p>{t.noStateReports}</p>
        {stateInfo?.hasGross && <button className="button" onClick={() => openGross(stateInfo.id)}>{t.reportedPrices}</button>}
      </section>}
      {step === 'crop' && state && district && <>
        {!local.size && stateInfo?.hasGross && <button className="button"
          onClick={() => openGross(stateInfo.id)}>{t.reportedPrices}</button>}
        <NationalChoices key={district.districtId} choices={cropChoices} {...{ language, format, t }} categories
          releaseId={state.releaseId} searchLabel={t.searchCrop} choose={(cropId) => select({ stateId: state.stateId, districtId: district.districtId, cropId })} />
        <button ref={exclusionsTrigger} className="button" aria-expanded={showExclusions}
          onClick={() => setShowExclusions(!showExclusions)}>{t.excludedCrops}</button>
        {showExclusions && entry && <Suspense fallback={<p role="status">{t.loading}</p>}>
          <NationalExclusions entry={entry} state={state} exclusions={exclusions}
            update={updateExclusions} trigger={exclusionsTrigger} t={t} />
        </Suspense>}
      </>}
    </>}
  </section>
}

export function NationalLoading({ t }: { t: Messages }) {
  return <div className="national-loading state-panel" role="status" aria-busy="true">
    <span className="sr-only">{t.loading}</span>
    <div className="skeleton skeleton-heading" /><div className="skeleton skeleton-hero" />
  </div>
}
