import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { Messages } from '../i18n/en'
import { fill } from '../i18n/fill'
import type { Formatters } from '../lib/format'
import type { Manifest, V2District, V2State, V2StateHealth } from '../lib/contracts'
import { loadV2Reader } from '../lib/v2-reader'
import type { V2Entry, V2Selection, V2SelectionSnapshot } from '../lib/published-v2'
import type { DistrictChoice, DistrictSuggestion, LocationFailure, LocationFix } from '../lib/resolve-district'
import type { Settings } from '../lib/settings'
import { LanguageGrid } from './LanguageGrid'
import { CoverageDate } from './NationalDated'
import { matchesChoice, NationalChoices, popularCrops } from './NationalChoices'
import { asManifest, NationalToday } from './NationalToday'
import './National.css'

const GrossPrices = lazy(() => import('./GrossPrices'))
const NationalHealth = lazy(() => import('./Health').then(({ NationalHealth }) => ({ default: NationalHealth })))

type Reader = typeof import('../lib/published-v2')
type Picker = Awaited<ReturnType<Reader['openPicker']>>
type Step = 'language' | 'state' | 'district' | 'crop' | 'coverage' | 'suggestions' | 'today'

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

type Session = { reader: Reader; picker: Picker }
type SelectionDraft = { state?: V2State; district?: V2District; cropId?: string }

function initialSelection(settings: Settings) {
  // Original pilot district IDs carry their state prefix. Always resolve it against the catalogue.
  const stateId = settings.stateId ?? settings.districtId?.split('-')[0]
  return { stateId, districtId: settings.districtId, cropId: settings.cropId }
}

export default function NationalFlow(props: NationalProps) {
  const { settings, update, route, offline, currentDate, format, t, onManifest } = props
  const { language } = settings
  const initial = useRef(initialSelection(settings))
  const [step, setStep] = useState<Step>(() => settings.nationalLanguageChosen || settings.districtId ||
    settings.stateId || settings.cropId || settings.language === 'hi' ? 'state' : 'language')
  const [session, setSession] = useState<Session>()
  const [draft, setDraft] = useState<SelectionDraft>({})
  const [entry, setEntry] = useState<V2Entry>()
  const [snapshot, setSnapshot] = useState<V2SelectionSnapshot>()
  const [busy, setBusy] = useState(step !== 'language' && !route.startsWith('#/reported') && route !== '#/health')
  const [failed, setFailed] = useState(false)
  const [missing, setMissing] = useState(false)
  const [location, setLocation] = useState<DistrictSuggestion>()
  const [locating, setLocating] = useState(false)
  const [exclusions, setExclusions] = useState<V2StateHealth['exclusions']>()
  const [exclusionQuery, setExclusionQuery] = useState('')
  const active = useRef(0)
  const locationRequest = useRef(0)
  const locationFix = useRef<LocationFix | null>(null)
  const retry = useRef<() => void>(undefined)
  const readerRequest = useRef<Promise<Reader> | undefined>(undefined)
  const heading = useRef<HTMLHeadingElement>(null)
  const offlinePreviously = useRef(offline)
  const starting = useRef<Promise<Session> | undefined>(undefined)
  const hasEntered = useRef(false)
  const gross = route.startsWith('#/reported')
  const health = route === '#/health'
  const { state, district } = draft

  function move(next: Step) {
    locationRequest.current++
    locationFix.current = null
    setLocating(false)
    setStep(next)
  }

  useEffect(() => {
    if (gross || health || busy) return
    if (document.scrollingElement) document.scrollingElement.scrollTop = 0
    if (step !== 'today') heading.current?.focus({ preventScroll: true })
  }, [step, busy, gross, health, location])

  useEffect(() => {
    if (gross || health) {
      locationRequest.current++
      locationFix.current = null
    }
  }, [gross, health])

  useEffect(() => () => {
    active.current++
    locationRequest.current++
    locationFix.current = null
    hasEntered.current = false
  }, [])

  const read = () => readerRequest.current ??= loadV2Reader()

  async function open(token: number) {
    const pending = starting.current ??= read().then(async (reader) => ({ reader, picker: await reader.openPicker() }))
    try {
      const value = await pending
      if (token === active.current) {
        setSession(value)
        setEntry(value.picker.entry)
        onManifest(asManifest(value.picker.entry))
      }
      return value
    } catch (error) {
      if (starting.current === pending) starting.current = undefined
      throw error
    }
  }

  function run(action: (token: number) => Promise<void>) {
    const token = ++active.current
    retry.current = () => run(action)
    setBusy(true)
    setLocating(false)
    setFailed(false)
    void action(token).catch(() => {
      if (token === active.current) setFailed(true)
    }).finally(() => {
      if (token === active.current) setBusy(false)
    })
  }

  function ready(result: V2SelectionSnapshot, token: number, save = false) {
    if (token !== active.current) return
    const { entry, state, district, cropId } = result.comparison
    setEntry(entry)
    onManifest(asManifest(entry))
    setSnapshot(result)
    setDraft({ state, district, cropId })
    setLocation(undefined)
    setMissing(false)
    setStep('today')
    if (save) update({ stateId: state.stateId, districtId: district.districtId, cropId, nationalLanguageChosen: true })
  }

  function select(value: V2Selection) {
    move(step)
    run(async (token) => {
      const { picker } = await open(token)
      if (token !== active.current) return
      ready(await picker.select(value), token, true)
    })
  }

  async function pickState(picker: Picker, stateId: string, token: number, districtId?: string | null, cropId?: string | null) {
    const next = await picker.loadState(stateId)
    if (token !== active.current) return
    setEntry(picker.entry)
    setExclusions(undefined)
    setExclusionQuery('')
    setDraft({ state: next, cropId: cropId ?? undefined })
    const info = picker.entry.catalogue.states.find(({ id }) => id === stateId)!
    if (!info.hasComparison && !info.hasGross) {
      move('coverage')
      return
    }
    if (!districtId || !next.districts.some(({ id }) => id === districtId)) {
      move(next.districts.length ? 'district' : 'coverage')
      return
    }
    const network = await picker.loadDistrict(next, districtId)
    if (token !== active.current) return
    setEntry(picker.entry)
    setDraft({ state: next, district: network, cropId: cropId ?? undefined })
    if (cropId && next.crops.some(({ id }) => id === cropId)) {
      ready(await picker.select({ stateId, districtId, cropId }), token, true)
    } else {
      move('crop')
    }
  }

  function start(reconnect = false) {
    run(async (token) => {
      const ids = initial.current
      const stateId = ids.stateId
      if (stateId && ids.districtId && ids.cropId) {
        const reader = await read()
        try {
          const selection = { stateId, districtId: ids.districtId, cropId: ids.cropId }
          const result = await reader.loadSelection(selection, {
            reconnect, showSaved: (saved) => {
              if (token === active.current) {
                ready(saved, token)
                setBusy(false)
              }
            },
          })
          ready(result, token)
          return
        } catch (error) {
          if (!(error instanceof reader.V2LoadError && error.code === 'scope' &&
            ['states', 'districts', 'comparison'].includes(error.path))) throw error
        }
      }
      if (token !== active.current) return
      const { picker } = await open(token)
      if (token !== active.current) return
      if (stateId && picker.entry.catalogue.states.some(({ id }) => id === stateId)) {
        setMissing(Boolean(ids.districtId || ids.cropId))
        await pickState(picker, stateId, token, ids.districtId, ids.cropId)
      } else {
        setMissing(Boolean(stateId || ids.districtId || ids.cropId))
        move('state')
      }
    })
  }

  // Entry work belongs to this navigation, never to location or render.
  const lifecycle = useRef({ start, step, gross, health })
  useEffect(() => { lifecycle.current = { start, step, gross, health } })
  useEffect(() => {
    const screen = lifecycle.current
    if (screen.gross || screen.health || screen.step === 'language' || hasEntered.current) return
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
    if (!reconnect || gross || health || step === 'language') return
    if (failed && retry.current) {
      retry.current()
    } else if (snapshot && !busy && step === 'today') {
      const { state, district, cropId } = snapshot.comparison
      initial.current = { stateId: state.stateId, districtId: district.districtId, cropId }
      starting.current = undefined
      lifecycle.current.start(true)
    }
  }, [offline, gross, health, step, snapshot, busy, failed])

  function chooseState(stateId: string, districtId?: string) {
    setLocation(undefined)
    move('state')
    run(async (token) => {
      const { picker } = await open(token)
      if (token !== active.current) return
      await pickState(picker, stateId, token, districtId ?? (missing ? initial.current.districtId : undefined),
        missing ? (draft.cropId ?? initial.current.cropId) : undefined)
    })
  }

  function chooseDistrict(districtId: string, retainedCrop?: string) {
    if (!state) return
    setLocation(undefined)
    move('district')
    run(async (token) => {
      const { picker } = await open(token)
      if (token !== active.current) return
      await pickState(picker, state.stateId, token, districtId, retainedCrop ?? (missing ? draft.cropId : undefined))
    })
  }

  function locate() {
    if (!session) return
    const { reader, picker } = session
    const request = ++locationRequest.current
    const isActive = () => locationRequest.current === request
    const show = (value: DistrictSuggestion) => {
      if (!isActive()) return
      locationFix.current = null
      setLocating(false)
      setLocation(value)
      if ('choices' in value) setStep('suggestions')
    }
    const fail = (reason: LocationFailure) => show({ reason })
    setLocating(true)
    setLocation(undefined)
    if (!navigator.geolocation) {
      fail('locationUnavailable')
      return
    }
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      if (!isActive()) return
      locationFix.current = { longitude: coords.longitude, latitude: coords.latitude, accuracy: coords.accuracy }
      void import('../lib/resolve-district').then(({ suggestDistricts }) => suggestDistricts(() => isActive() ? locationFix.current : null, async () => {
        const states = picker.entry.catalogue.states.filter(({ hasPolygons }) => hasPolygons)
        return Promise.all(states.map(async ({ id: stateId }) => {
          const index = await picker.loadState(stateId)
          const polygons = await reader.loadPolygons(picker.entry, index)
          return { stateId, features: polygons?.features ?? [],
            districts: index.districts.map(({ id: districtId, names }) => ({ stateId, districtId, names })) }
        }))
      }, () => reader.loadAnchors(picker.entry))).then(show, () => fail('locationUnavailable'))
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
  const locationButton = <button className="button" disabled={locating} onClick={locate}>{locating ? t.finding : t.location}</button>
  const homeHash = '#/'
  function openGross(stateId?: string) {
    move(step)
    setLocation(undefined)
    window.location.hash = stateId ? `#/reported/${stateId}` : '#/reported'
  }

  if (gross || health) return <Suspense fallback={<NationalLoading t={t} />}>
    {gross ? <GrossPrices {...{ route, offline, currentDate, format, t, language, entry }}
      back={() => { window.location.hash = homeHash }} />
      : <NationalHealth {...{ entry, offline, currentDate, format, t }} />}
  </Suspense>

  if (step === 'today' && snapshot) return <NationalToday {...props} snapshot={snapshot}
    pending={busy}
    retry={failed ? retry.current : snapshot.error ? () => {
      const { state, district, cropId } = snapshot.comparison
      initial.current = { stateId: state.stateId, districtId: district.districtId, cropId }
      start(true)
    } : undefined}
    changeArea={() => {
      const { state, district } = snapshot.comparison
      setDraft({ state, district })
      move('state')
      run(async (token) => { await open(token) })
      if (route !== homeHash) window.location.hash = homeHash
    }}
    openGross={openGross}
    chooseDistrict={(id) => chooseDistrict(id, snapshot.comparison.cropId)}
    selectCrop={(cropId) => select({ stateId: snapshot.comparison.state.stateId,
      districtId: snapshot.comparison.district.districtId, cropId })} />

  const title = step === 'language' ? t.chooseLanguage : step === 'state' ? t.chooseState
    : step === 'district' ? t.chooseDistrict : step === 'crop' ? t.chooseCrop
      : step === 'suggestions' && location && 'choices' in location
        ? location.polygon ? t.locationConfirm : t.locationNearby : stateInfo?.names[language] ?? t.chooseState
  const back = step === 'district' || step === 'coverage' || step === 'suggestions'
    ? () => { setLocation(undefined); move('state') } : step === 'crop' ? () => move('district') : undefined

  return <section className="national national-area stack">
    <header className="national-heading">
      <h1 ref={heading} tabIndex={-1}>{title}</h1>
      {stateInfo && (step === 'district' || step === 'crop') && <p>{stateInfo.names[language]}
        {step === 'crop' && district && <> · {state?.districts.find(({ id }) => id === district.districtId)?.names[language]}</>}</p>}
      {entry && step !== 'language' && <CoverageDate {...{ entry, currentDate, format, t }} saved={offline} />}
    </header>
    {back && !busy && <div className="national-actions">
      <button className="button" onClick={back}>{step === 'suggestions' ? t.locationManual
        : step === 'coverage' ? t.changeState : t.back}</button>
    </div>}
    {snapshot && <div className="national-actions">
      <button className="button" onClick={() => {
        active.current++
        setBusy(false)
        setFailed(false)
        move('today')
      }}>{t.backToSaved}</button>
    </div>}
    {missing && <p className="notice" role="status">{t.missingSelection}</p>}
    {location && 'reason' in location && <p className="notice" role="status">{t[location.reason]}</p>}
    {failed ? <section className="state-panel" role="alert">
      <h2>{t.error}</h2><p>{offline ? t.noSavedPrices : t.errorBody}</p>
      <button className="button" onClick={() => retry.current?.()}>{t.retry}</button>
    </section> : busy ? <NationalLoading t={t} /> : <>
      {step === 'language' && <>
        <LanguageGrid language={language} choose={(language) => update({ language })} t={t} availableOnly />
        <button className="button primary full" onClick={() => {
          update({ nationalLanguageChosen: true })
          setBusy(true)
          move('state')
        }}>{t.next}</button>
        <p className="meta">{t.languageTrust}</p>
      </>}
      {step === 'state' && entry && <>
        <div className="national-actions">{locationButton}
          {entry.catalogue.states.some(({ hasGross }) => hasGross) && <button className="button" onClick={() => openGross()}>{t.reportedPrices}</button>}
        </div>
        <NationalChoices choices={stateChoices} {...{ language, format, t }} searchLabel={t.searchStates} choose={chooseState} limit={36} />
      </>}
      {step === 'district' && state && <>
        <div className="national-actions">{locationButton}</div>
        <NationalChoices key={state.stateId} choices={districtChoices} {...{ language, format, t }}
          searchLabel={t.searchDistrict} choose={chooseDistrict} />
      </>}
      {step === 'suggestions' && location && 'choices' in location && <ul className="national-options" role="list">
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
          searchLabel={t.searchCrop} choose={(cropId) => select({ stateId: state.stateId, districtId: district.districtId, cropId })} />
        {!exclusions && <button className="button" onClick={() => run(async (token) => {
          const { reader, picker } = await open(token)
          if (token !== active.current) return
          const index = await picker.loadState(state.stateId)
          if (token !== active.current) return
          const report = await reader.loadStateHealth(picker.entry, index)
          if (token === active.current) setExclusions(report.exclusions)
        })}>{t.excludedCrops}</button>}
        {exclusions && <section className="state-panel stack compact">
          <h2>{t.excludedCrops}</h2>
          <label className="national-field">{t.searchCrop}<input type="search" value={exclusionQuery}
            onChange={({ target }) => setExclusionQuery(target.value)} /></label>
          {exclusions.length ? <ul role="list">{exclusions.filter(({ sourceLabel }) => matchesChoice(exclusionQuery, sourceLabel)).slice(0, 20)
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
