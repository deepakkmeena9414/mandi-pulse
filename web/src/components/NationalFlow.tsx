import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ComparisonMessages as Messages } from '../i18n/en-comparison'
import { fill } from '../i18n/fill'
import type { Formatters } from '../lib/format'
import type { Manifest, V2District, V2State, V2StateHealth } from '../lib/contracts'
import { loadV2Comparison, loadV2Details } from '../lib/v2-reader'
import type { V2Entry, V2Selection, V2SelectionSnapshot } from '../lib/published-v2'
import type { DistrictChoice, DistrictSuggestion, LocationFailure, LocationFix } from '../lib/resolve-district'
import type { Settings } from '../lib/settings'
import { ScreenCopy } from '../i18n/ScreenCopy'
import { CoverageDate } from './NationalDated'
import { matchesChoice, NationalChoices, popularCrops } from './NationalChoices'
import { asManifest, restoredStateId } from '../lib/national-manifest'
import { NationalToday } from './NationalToday'
import './National.css'

const GrossPrices = lazy(() => import('./GrossPrices'))
const NationalHealth = lazy(() => import('./NationalHealth'))

type Reader = typeof import('../lib/v2-comparison')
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
  exclusions?: V2StateHealth['exclusions'] | 'error'
  location?: DistrictSuggestion
  // A comparison can be parked while browsing another area. Returning restores its entire release.
  comparison?: V2SelectionSnapshot
}>

function initialSelection(settings: Settings) {
  const { districtId, cropId } = settings
  return { stateId: restoredStateId(districtId, settings.stateId), districtId, cropId }
}

export default function NationalFlow(props: NationalProps) {
  const { settings, update, route, offline, currentDate, format, t, onManifest } = props
  const { language } = settings
  const initial = useRef(initialSelection(settings))
  const [step, setStep] = useState<Step>('state')
  const [display, setDisplay] = useState<DisplayedRelease>()
  const displayed = useRef<DisplayedRelease>(undefined)
  // Async location and detail reads see the new release as soon as it is queued for display.
  const publish = useCallback((next: DisplayedRelease) => {
    displayed.current = next
    setDisplay(next)
  }, [])
  const { entry, saved, state, district, comparison: snapshot, exclusions, location } = display ?? {}
  const [busy, setBusy] = useState(!route.startsWith('#/reported') && route !== '#/health')
  const [failed, setFailed] = useState(false)
  const [missing, setMissing] = useState(false)
  const [locating, setLocating] = useState(false)
  const [exclusionRequest, setExclusionRequest] = useState(0)
  const [exclusionQuery, setExclusionQuery] = useState('')
  const active = useRef(0)
  const areaRefresh = useRef<number>(undefined)
  const locationRequest = useRef(0)
  const locationFix = useRef<LocationFix | null>(null)
  const retry = useRef<() => void>(undefined)
  const readerRequest = useRef<Promise<Reader> | undefined>(undefined)
  const heading = useRef<HTMLHeadingElement>(null)
  const locationRetry = useRef<HTMLButtonElement>(null)
  const focusedSuggestion = useRef<HTMLElement>(null)
  const offlinePreviously = useRef(offline)
  const pickerCache = useRef<Picker>(undefined)
  const [refreshing, setRefreshing] = useState(false)
  const hasEntered = useRef(false)
  const gross = route.startsWith('#/reported')
  const health = route === '#/health'

  useLayoutEffect(() => {
    const suggestion = focusedSuggestion.current
    if (suggestion && !suggestion.isConnected && locationRetry.current) {
      if (document.activeElement === document.body) locationRetry.current.focus()
      focusedSuggestion.current = null
    }
  }, [location])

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
    locationRequest.current++
    locationFix.current = null
    hasEntered.current = false
  }, [])

  const read = () => readerRequest.current ??= loadV2Comparison()

  async function open(from?: DisplayedRelease) {
    const seed = from?.entry
    if (seed && pickerCache.current?.entry.pointer === seed.pointer) return pickerCache.current
    const reader = await read()
    const picker = await reader.openPicker(seed)
    pickerCache.current = picker
    return picker
  }

  useEffect(() => {
    if (entry) onManifest(asManifest(entry))
  }, [entry, onManifest])

  useEffect(() => {
    if (!exclusionRequest || !entry || !state || step !== 'crop') return
    let active = true
    const show = (exclusions: DisplayedRelease['exclusions']) => {
      const current = displayed.current
      if (active && current?.entry === entry && current.state === state) publish({ ...current, exclusions })
    }
    void loadV2Details().then((reader) => reader.loadStateHealth(entry, state))
      .then(({ exclusions }) => show(exclusions), () => show('error'))
    return () => { active = false }
  }, [entry, state, step, exclusionRequest, publish])

  function run(action: (token: number) => Promise<void>, background = false) {
    const token = ++active.current
    retry.current = () => run(action, background)
    setRefreshing(background)
    if (!background) {
      setBusy(true)
      setLocating(false)
    }
    setFailed(false)
    void action(token).catch(() => {
      if (token === active.current) setFailed(true)
    }).finally(() => {
      if (token === active.current) {
        setRefreshing(false)
        setBusy(false)
      }
    })
  }

  function ready(result: V2SelectionSnapshot, token: number, save = false, showComparison = true) {
    if (token !== active.current) return
    const { entry, state, district, cropId } = result.comparison
    const current = displayed.current
    publish({
      entry, saved: result.saved, state, district, comparison: result,
      location: current?.entry.pointer.releaseId === entry.pointer.releaseId ? current.location : undefined,
      exclusions: current?.state?.releaseId === state.releaseId && current.state.stateId === state.stateId
        ? current.exclusions : undefined,
    })
    if (showComparison) {
      setMissing(false)
      move('today')
    }
    if (save && !result.saved) {
      update({ stateId: state.stateId, districtId: district.districtId, cropId, nationalLanguageChosen: true })
      if (showComparison && window.location.hash === '#/onboarding') window.location.hash = '#/'
    }
  }

  function select(value: V2Selection) {
    move(step)
    run(async (token) => {
      const current = snapshot?.comparison
      if (offline && snapshot && current?.state.stateId === value.stateId &&
          current.district.districtId === value.districtId && current.cropId === value.cropId) {
        ready({ ...snapshot, saved: true }, token)
        return
      }
      await confirm(await open(display), value, token)
    })
  }

  async function confirm(picker: Picker, value: V2Selection, token: number) {
    if (token !== active.current) return
    try {
      ready(await picker.confirm(value), token, true)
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

  async function pickState(picker: Picker, stateId: string, token: number, districtId?: string | null, cropId?: string | null) {
    const current = displayed.current
    const known = current && {
      state: current.state?.stateId === stateId ? current.state : current.comparison?.comparison.state,
      district: current.district?.districtId === districtId ? current.district : current.comparison?.comparison.district,
    }
    const { entry, state, district, hasReports } = await picker.loadArea(stateId, districtId, known)
    if (token !== active.current) return
    setExclusionRequest(0)
    setExclusionQuery('')
    if (district && cropId && state.crops.some(({ id }) => id === cropId)) {
      await confirm(picker, { stateId, districtId: district.districtId, cropId }, token)
    } else {
      const saved = offline || Boolean(current?.saved && current.entry.pointer.releaseId === entry.pointer.releaseId)
      publish({ entry, saved, state, district, comparison: snapshot })
      move(district ? 'crop' : hasReports && state.districts.length ? 'district' : 'coverage')
    }
  }

  function start(reconnect = false) {
    run(async (token) => {
      const ids = initial.current
      const stateId = ids.stateId
      if (stateId && ids.districtId && ids.cropId) {
        const reader = await read()
        let previous = snapshot
        try {
          const selection = { stateId, districtId: ids.districtId, cropId: ids.cropId }
          const result = await reader.loadSelection(selection, {
            reconnect, showSaved: (saved) => {
              if (token === active.current && !previous) {
                ready(saved, token)
                previous = saved
                setRefreshing(true)
                setBusy(false)
              }
            },
          })
          // Once a comparison is displayed, a refresh owns the data and the farmer owns navigation.
          const next = result.saved && previous ? { ...previous, saved: true, error: result.error } : result
          ready(next, token, Boolean(settings.stateId && stateId !== settings.stateId), !previous)
          return
        } catch (error) {
          if (previous && error instanceof reader.V2LoadError) {
            ready({ ...previous, saved: true, error }, token, false, false)
            return
          }
          if (!(error instanceof reader.V2LoadError && error.code === 'scope' &&
            ['states', 'districts', 'comparison'].includes(error.path))) throw error
        }
      }
      if (token !== active.current) return
      const picker = await open()
      if (token !== active.current) return
      if (stateId && picker.entry.catalogue.states.some(({ id }) => id === stateId)) {
        setMissing(Boolean(ids.districtId || ids.cropId))
        await pickState(picker, stateId, token, ids.districtId, ids.cropId)
      } else {
        setMissing(Boolean(stateId || ids.districtId || ids.cropId))
        publish({ entry: picker.entry, saved: false })
        move('state')
      }
    }, Boolean(snapshot))
  }

  // Entry work belongs to this navigation, never to location or render.
  const lifecycle = useRef({ start, step, gross, health })
  useEffect(() => { lifecycle.current = { start, step, gross, health } })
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
      const { state, district, cropId } = snapshot.comparison
      initial.current = { stateId: state.stateId, districtId: district.districtId, cropId }
      lifecycle.current.start(true)
    }
  }, [offline, gross, health, step, snapshot, busy, failed])

  function chooseState(stateId: string, districtId?: string) {
    move('state')
    run(async (token) => {
      const picker = await open(display)
      if (token !== active.current) return
      await pickState(picker, stateId, token, districtId ?? (missing ? initial.current.districtId : undefined),
        missing ? initial.current.cropId : undefined)
    })
  }

  function changeArea() {
    move('state')
    if (route !== '#/') window.location.hash = '#/'
    if (offline || busy || refreshing) return
    run(async (token) => {
      areaRefresh.current = token
      try {
        const { entry } = await open()
        const current = displayed.current
        if (token !== active.current || !current) return
        if (entry.pointer.releaseId === current.entry.pointer.releaseId) publish({ ...current, entry, saved: false })
        else publish({ entry, saved: false, comparison: current.comparison && { ...current.comparison, saved: true } })
      } catch {
        if (token === active.current) keepSaved()
      } finally {
        if (areaRefresh.current === token) areaRefresh.current = undefined
      }
    }, true)
  }

  function chooseDistrict(districtId: string, retainedCrop?: string) {
    if (!state) return
    move('district')
    run(async (token) => {
      const picker = await open(display)
      if (token !== active.current) return
      await pickState(picker, state.stateId, token, districtId, retainedCrop ?? (missing ? initial.current.cropId : undefined))
    })
  }

  function locate() {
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
      void import('../lib/national-location').then(async ({ findDistrict }) => {
        while (fix()) {
          const current = displayed.current
          const sameEntry = () => displayed.current?.entry === current?.entry
          try {
            const picker = await open(current)
            const source = picker.entry
            // A fix can finish against a predecessor while a new release is being displayed.
            const result = await findDistrict(picker, () => sameEntry() ? fix() : null, current?.state)
            if (!sameEntry()) continue
            show(result, 'choices' in result ? source : undefined)
            return
          } catch (error) {
            if (sameEntry()) throw error
          }
        }
      }).catch(() => fail('locationUnavailable'))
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
  const locationButton = <button ref={locationRetry} className="button" disabled={locating} onClick={locate}>{locating ? t.finding : t.location}</button>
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
    retry={failed ? retry.current : snapshot.error ? () => {
      const { state, district, cropId } = snapshot.comparison
      initial.current = { stateId: state.stateId, districtId: district.districtId, cropId }
      start(true)
    } : undefined}
    changeArea={changeArea}
    changeCrop={() => {
      move('crop')
      if (route !== homeHash) window.location.hash = homeHash
    }}
    openGross={openGross}
    chooseDistrict={(id) => chooseDistrict(id, snapshot.comparison.cropId)}
    selectCrop={(cropId) => select({ stateId: snapshot.comparison.state.stateId,
      districtId: snapshot.comparison.district.districtId, cropId })} />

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
        if (busy || areaRefresh.current === active.current) {
          active.current++
          setBusy(false)
          setRefreshing(false)
        }
        const token = active.current
        setFailed(false)
        ready(snapshot, token)
      }}>{t.backToSaved}</button>
    </div>}
    {offline && step === 'state' && <button className="button" onClick={() => openGross()}>{t.reportedPrices}</button>}
    {saved && <p className="notice" role="status">{t.savedQuotes}</p>}
    {missing && <p className="notice" role="status">{t.missingSelection}</p>}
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
        onFocus={({ target }) => { focusedSuggestion.current = target }}>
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
        <button className="button" aria-expanded={exclusionRequest > 0}
          onClick={() => setExclusionRequest(exclusionRequest ? 0 : 1)}>{t.excludedCrops}</button>
        {exclusionRequest > 0 && <section className="state-panel stack compact">
          <h2>{t.excludedCrops}</h2>
          <label className="national-field">{t.searchCrop}<input type="search" value={exclusionQuery}
            onChange={({ target }) => setExclusionQuery(target.value)} /></label>
          {exclusions === 'error' ? <>
            <p role="alert">{t.errorBody}</p>
            <button className="button" onClick={() => setExclusionRequest(exclusionRequest + 1)}>{t.retry}</button>
          </> : !exclusions ? <p role="status">{t.loading}</p> : exclusions.length ? <ul role="list">{exclusions.filter(({ sourceLabel }) => matchesChoice(exclusionQuery, sourceLabel)).slice(0, 20)
            .map(({ sourceLabel, reason }) => <li key={`${sourceLabel}/${reason}`}><strong>{sourceLabel}</strong>
              <p>{reason.includes('unit') ? t.excludedUnit : t.excludedOther}</p></li>)}</ul> : <p>{t.noExcludedCrops}</p>}
        </section>}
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
