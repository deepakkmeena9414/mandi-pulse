import { lazy, Suspense, use, useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { CircleAlert, Moon, Sun, WifiOff, X } from 'lucide-react'
import { en, loadHindi } from './i18n/pilot-copy'
import NationalFlow from './national-entry'
import type { ComparisonMessages } from './i18n/en-comparison'
import { enWelcome } from './i18n/welcome'
import { hiWelcome } from './i18n/hi-welcome'
import { ScreenCopy } from './i18n/ScreenCopy'
import type { Catalogue, Manifest, ReleaseBundle } from './lib/contracts'
import { restoredStateId } from './lib/national-manifest'
import { formatters } from './lib/format'
import { todayInIst } from './lib/market-data'
import { localDataIsCurrent, reopenFirstView, watchLocalDataReset } from './lib/local-data'
import { firstOpenSelection, supportedSelection } from './lib/pilot-selection'
import type { Selection } from './lib/pilot-selection'
import { loadBundle, loadHealth } from './lib/published'
import type { BundleSnapshot } from './lib/published'
import { legacyDefaultSelection } from './lib/example-costs'
import { InvalidBundle } from './lib/published-checks'
import { installDismissedKey, loadSettings, saveSettings } from './lib/settings'
import type { Settings } from './lib/settings'
import { UpdateNotice } from './components/UpdateNotice'
import { Today } from './components/Today'
import { Logo } from './components/Logo'
import { BottomNav } from './components/BottomNav'
import { DetailSheet } from './components/DetailSheet'
import { LanguageGrid } from './components/LanguageGrid'
import { LazyPanel, PanelBoundary } from './components/LazyPanel'
import type { VoiceState } from './components/VoiceOverlay'
import { matchTranscript, startRecognition } from './lib/voice'
import type { VoiceFailure } from './lib/voice'

// The v1 reader and pilot flow remain the default build.
const nationalEnabled = import.meta.env.MODE === 'national'

const Welcome = lazy(() => import('./components/Welcome'))
const About = lazy(() => import('./components/About').then(({ About }) => ({ default: About })))
const SettingsScreen = lazy(() => import('./components/SettingsScreen').then(({ SettingsScreen }) => ({ default: SettingsScreen })))

// Let the national build discard these pilot-only lazy registrations and their preload lists.
const Health = /* @__PURE__ */ lazy(() => import('./components/Health').then(({ Health }) => ({ default: Health })))
const Onboarding = /* @__PURE__ */ lazy(() => import('./components/Onboarding').then(({ Onboarding }) => ({ default: Onboarding })))
const Alerts = /* @__PURE__ */ lazy(() => import('./components/Alerts').then(({ Alerts }) => ({ default: Alerts })))
const VoiceOverlay = /* @__PURE__ */ lazy(() => import('./components/VoiceOverlay').then(({ VoiceOverlay }) => ({ default: VoiceOverlay })))

const pickerRetryKey = 'mandiPulsePickerRetry'

const nationalMessages: Partial<Record<Settings['language'], Promise<ComparisonMessages>>> = {}
function loadNationalMessages(language: Settings['language']) {
  return nationalMessages[language] ??= language === 'hi'
    ? import('./i18n/hi-comparison').then(({ hiComparison }) => hiComparison)
    : import('./i18n/en-comparison').then(({ enComparison }) => enComparison)
}


type DataState = { key: string; status: 'error'; invalid: boolean } |
  { key: string; status: 'ready'; release: ReleaseBundle; saved: boolean; invalid?: boolean; cacheUnavailable?: boolean }

interface InstallPrompt extends Event {
  prompt: () => Promise<unknown>
}

function AppLoading() {
  const loading = document.documentElement.lang === 'hi-IN' ? hiWelcome.loading : enWelcome.loading
  return <div className="page loading-state stack" aria-busy="true" role="status">
    <span className="sr-only">{loading}</span>
    <div className="skeleton skeleton-heading" /><div className="skeleton skeleton-hero" />
  </div>
}

export function App() {
  return <PanelBoundary fallback={<main className="page"><section className="state-panel" role="alert">
    <h1>{enWelcome.screenError}</h1>
    <button className="button primary" onClick={() => window.location.reload()}>{enWelcome.reloadToRetry}</button>
  </section></main>}>
    <Suspense fallback={<AppLoading />}><LocalizedApp /></Suspense>
  </PanelBoundary>
}

function LocalizedApp() {
  const [settings, setSettings] = useState(loadSettings)
  const latestSettings = useRef(settings)
  const [storageError, setStorageError] = useState(false)
  const [landing, setLanding] = useState(() => !settings.cropId && !settings.districtId)
  const [areaDraft, setAreaDraft] = useState<Selection | null>(() => {
    const retryCrop = window.history.state?.[pickerRetryKey]
    return typeof retryCrop === 'string' || retryCrop === null ? { cropId: retryCrop, districtId: null } : null
  })
  const [route, setRoute] = useState(() => window.location.hash)
  const [languageMenu, setLanguageMenu] = useState(false)
  const [data, setData] = useState<DataState | null>(null)
  const [lastComparison, setLastComparison] = useState<Extract<DataState, { status: 'ready' }> | null>(null)
  const [retry, setRetry] = useState(0)
  const [attemptFailed, setAttemptFailed] = useState(false)
  const [install, setInstall] = useState<InstallPrompt | null>(null)
  const installDismissed = useRef(false)
  const [voice, setVoice] = useState<VoiceState | null>(null)
  const [voiceFailure, setVoiceFailure] = useState<VoiceFailure | null>(null)
  const [nationalManifest, setNationalManifest] = useState<Manifest>()
  const [healthCatalogue, setHealthCatalogue] = useState<Catalogue | null>(null)
  const stopSpeech = useRef<(() => void) | undefined>(undefined)
  const voiceDestination = useRef<string | null>(null)
  const voiceTrigger = useRef<HTMLElement | null>(null)
  const isHealth = route === '#/health'
  const isAbout = route === '#/about'
  const isPublic = isHealth || isAbout
  const isSettings = route === '#/settings' || route === '#/lang'
  const isOnboarding = route === '#/onboarding'
  const detail = /^#\/mandi\/([a-z0-9_-]+)(?:\?from=(map|ranked))?$/.exec(route)
  const detailId = detail?.[1]
  const view = route === '#/map' || detail?.[2] === 'map' ? 'map' : route === '#/ranked' || detail?.[2] === 'ranked' ? 'ranked' : route === '#/alerts' ? 'alerts' : 'today'
  const screen = isAbout ? 'about' : isHealth ? 'health' : isSettings ? 'settings' : isOnboarding ? 'onboarding' : view
  const useCatalogueDefault = landing && !areaDraft && !isOnboarding
  const requested = areaDraft ?? (isOnboarding ? { cropId: null, districtId: null } : landing ? legacyDefaultSelection : settings)
  const switchingArea = areaDraft !== null
  const key = useCatalogueDefault ? 'first-open'
    : requested.cropId && requested.districtId ? `${requested.districtId}/${requested.cropId}` : 'catalogue'
  const selectedData = nationalEnabled ? null : data?.key === key ? data : lastComparison?.key === key ? lastComparison : null
  const release = selectedData?.status === 'ready' ? selectedData.release : null
  const preferred = !nationalEnabled && release ? firstOpenSelection(release.catalogue) : undefined
  const { cropId, districtId } = useCatalogueDefault && preferred ? preferred : requested
  const requestedCrop = requested.cropId
  const requestedDistrict = requested.districtId
  const [offline, setOffline] = useState(() => !navigator.onLine)
  const [now, setNow] = useState(() => Date.now())
  const currentDate = useMemo(() => todayInIst(new Date(now)), [now])
  const [systemDark, setSystemDark] = useState(() => matchMedia('(prefers-color-scheme: dark)').matches)
  const dark = settings.theme === 'dark' || (settings.theme === 'system' && systemDark)
  const choosingLanguage = !settings.nationalLanguageChosen && !(settings.cropId && settings.districtId)
  const welcome = nationalEnabled && choosingLanguage && !isOnboarding && !isPublic && !isSettings && !route.startsWith('#/reported')
  const pilotCopy = nationalEnabled ? undefined : settings.language === 'hi' ? use(loadHindi()) : en
  const comparisonCopy = nationalEnabled && !welcome ? use(loadNationalMessages(settings.language)) : pilotCopy
  const t = nationalEnabled ? comparisonCopy ?? (settings.language === 'hi' ? hiWelcome : enWelcome) : pilotCopy!
  const { stateId, districtId: savedDistrictId, cropId: savedCropId } = settings
  const savedNationalSelection = useMemo(() => {
    if (!nationalEnabled) return
    const savedStateId = restoredStateId(savedDistrictId, stateId)
    return savedStateId && savedDistrictId && savedCropId
      ? { stateId: savedStateId, districtId: savedDistrictId, cropId: savedCropId } : undefined
  }, [stateId, savedDistrictId, savedCropId])
  const format = useMemo(() => formatters(settings.language), [settings.language])

  function update(patch: Partial<Settings>) {
    if (!localDataIsCurrent()) return
    const next = { ...latestSettings.current, ...patch }
    latestSettings.current = next
    setSettings(next)
    setStorageError(!saveSettings(next))
  }

  useEffect(() => () => stopSpeech.current?.(), [])
  useLayoutEffect(() => watchLocalDataReset(reopenFirstView), [])

  useEffect(() => {
    const changeRoute = () => setRoute(window.location.hash)
    if (window.history.state && Object.hasOwn(window.history.state, pickerRetryKey)) {
      const state = { ...window.history.state }
      delete state[pickerRetryKey]
      window.history.replaceState(state, '')
    }
    try {
      installDismissed.current = window.localStorage.getItem(installDismissedKey) === '1'
    } catch { /* Use in-memory state if storage is unavailable. */ }
    const offerInstall = (event: Event) => {
      event.preventDefault()
      if (!installDismissed.current) setInstall(event as InstallPrompt)
    }
    const clearInstall = () => setInstall(null)
    window.addEventListener('appinstalled', clearInstall)
    window.addEventListener('hashchange', changeRoute)
    window.addEventListener('beforeinstallprompt', offerInstall)
    return () => {
      window.removeEventListener('appinstalled', clearInstall)
      window.removeEventListener('hashchange', changeRoute)
      window.removeEventListener('beforeinstallprompt', offerInstall)
    }
  }, [])

  const showBundle = useEffectEvent(nationalEnabled ? () => {} : (selection: Selection, loadedKey: string, result: BundleSnapshot) => {
    if (loadedKey !== key || isPublic) return
    if (switchingArea && selection.districtId) {
      if (!supportedSelection(result.release.catalogue, selection)) {
        setData({ key, status: 'error', invalid: true })
        return
      }
      update(selection)
      setLanding(false)
      setAreaDraft(null)
      if (voiceDestination.current || isOnboarding) {
        window.location.hash = voiceDestination.current ?? '#/'
        voiceDestination.current = null
      }
    }
    const ready = { key, status: 'ready' as const, ...result }
    setData(ready)
    const { catalogue } = result.release
    if (supportedSelection(catalogue, useCatalogueDefault ? firstOpenSelection(catalogue) : selection)) setLastComparison(ready)
  })

  const showLoadError = useEffectEvent(nationalEnabled ? () => {} : (failedKey: string, error: unknown) => {
    if (failedKey !== key) return
    const invalid = error instanceof InvalidBundle
    setData(selectedData?.status === 'ready' ? { ...selectedData, saved: true, invalid } : { key, status: 'error', invalid })
  })

  useEffect(() => {
    if (isPublic || nationalEnabled) return
    let active = true
    const selection = requestedCrop && requestedDistrict
      ? { cropId: requestedCrop, districtId: requestedDistrict } : { cropId: null, districtId: null }
    loadBundle(selection, (snapshot) => {
      if (active) showBundle(selection, key, snapshot)
    }, useCatalogueDefault).then(
      (result) => {
        if (!active) return
        showBundle(selection, key, result)
        if (result.saved && offline) return
        void loadHealth(result.saved ? undefined : result.release.manifest).then(({ report }) => {
          if (active) setAttemptFailed(report.status !== 'ok')
        }, () => { if (active) setAttemptFailed(false) })
      },
      (error: unknown) => {
        if (active) showLoadError(key, error)
      },
    )
    return () => { active = false }
  }, [requestedCrop, requestedDistrict, useCatalogueDefault, key, isPublic, offline, retry])

  useEffect(() => {
    const theme = matchMedia('(prefers-color-scheme: dark)')
    const updateTheme = (event: MediaQueryListEvent) => setSystemDark(event.matches)
    const updateConnection = () => setOffline(!navigator.onLine)
    const updateDate = () => setNow(Date.now())
    const timer = window.setInterval(updateDate, 30_000)
    let midnight = 0
    function scheduleMidnight() {
      const day = todayInIst()
      const next = Date.parse(`${day}T00:00:00+05:30`) + 86_400_000
      midnight = window.setTimeout(() => {
        updateDate()
        scheduleMidnight()
      }, Math.max(1, next - Date.now()))
    }
    if (nationalEnabled) scheduleMidnight()
    theme.addEventListener('change', updateTheme)
    window.addEventListener('online', updateConnection)
    window.addEventListener('offline', updateConnection)
    window.addEventListener('focus', updateDate)
    document.addEventListener('visibilitychange', updateDate)
    return () => {
      window.clearInterval(timer)
      window.clearTimeout(midnight)
      theme.removeEventListener('change', updateTheme)
      window.removeEventListener('online', updateConnection)
      window.removeEventListener('offline', updateConnection)
      window.removeEventListener('focus', updateDate)
      document.removeEventListener('visibilitychange', updateDate)
    }
  }, [])

  useLayoutEffect(() => {
    document.documentElement.lang = settings.language === 'hi' ? 'hi-IN' : 'en-IN'
    document.documentElement.dataset.textScale = String(settings.textScale)
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    document.title = t.brand
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#211914' : '#FCF8EE')
  }, [settings, dark, t.brand])

  useLayoutEffect(() => {
    if (document.scrollingElement) document.scrollingElement.scrollTop = 0
  }, [screen])

  const crop = release?.catalogue.crops.find(({ id }) => id === cropId)
  const district = release?.catalogue.districts.find(({ id, stateId }) => id === districtId && crop?.stateIds.includes(stateId))
  const speechCatalogue = release?.catalogue ?? (isPublic ? healthCatalogue : null)

  const localDistricts = new Set(district ? [district.id, ...district.neighbourIds] : [])
  const voiceMarkets = district ? (release?.markets[district.stateId]?.markets ?? []).filter(
    (market) => market.displayDistrictId !== null && localDistricts.has(market.displayDistrictId),
  ) : []
  const speechMatch = !nationalEnabled && voice?.transcript
    ? matchTranscript(voice.transcript, speechCatalogue?.crops ?? [], voiceMarkets) : null

  function stopVoice() {
    stopSpeech.current?.()
    stopSpeech.current = undefined
  }

  function closeVoice(restoreFocus = true) {
    stopVoice()
    setVoice(null)
    if (restoreFocus) requestAnimationFrame(() => voiceTrigger.current?.focus())
  }

  function openCropPicker(reason: VoiceFailure | null = null) {
    closeVoice(false)
    voiceDestination.current = null
    setVoiceFailure(reason)
    setAreaDraft({ cropId, districtId: null })
    window.location.hash = '#/'
  }

  function speak() {
    voiceTrigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    setVoice({ transcript: '', phase: 'starting' })
    stopSpeech.current = startRecognition(settings.language, {
      listening: () => setVoice({ transcript: '', phase: 'listening' }),
      result: (transcript, final) => {
        if (final) {
          const match = matchTranscript(transcript, speechCatalogue?.crops ?? [], voiceMarkets)
          if (!match.crop && !match.market) { openCropPicker('voiceNoMatch'); return }
        }
        setVoice({ transcript, phase: final ? 'ready' : 'listening' })
      },
      fallback: openCropPicker,
    })
  }

  function useVoiceResult() {
    const selectedCrop = speechMatch?.crop ?? crop
    if (!selectedCrop) { openCropPicker('voiceNoMatch'); return }
    const destination = speechMatch?.market ? `#/mandi/${speechMatch.market.id}` : '#/'
    closeVoice(false)
    if (selectedCrop.id === cropId && districtId) {
      window.location.hash = destination
      if (destination === '#/' && view === 'today') document.querySelector<HTMLElement>('.today-header h1')?.focus()
    } else if (district && selectedCrop.stateIds.includes(district.stateId)) {
      voiceDestination.current = destination
      setAreaDraft({ cropId: selectedCrop.id, districtId: district.id })
    } else {
      setAreaDraft({ cropId: selectedCrop.id, districtId: null })
      window.location.hash = '#/'
    }
  }

  function saveTrip(trip: Settings['trip']) {
    update({ trip, cropId, districtId })
    setLanding(false)
  }

  function saveLot(lot: Settings['lot']) {
    update({ lot, cropId, districtId })
    setLanding(false)
  }

  function updateOnboarding(patch: Partial<Settings>) {
    if ((areaDraft || isOnboarding) && (patch.cropId || patch.districtId)) {
      setAreaDraft({ ...{ cropId, districtId }, ...patch })
    } else {
      if (patch.cropId || patch.districtId) setLanding(false)
      update(patch)
    }
  }

  function cancelArea() {
    setAreaDraft(null)
    setVoiceFailure(null)
    voiceDestination.current = null
    if (isOnboarding) window.location.hash = '#/'
  }

  function backToComparison() {
    cancelArea()
    window.location.hash = '#/'
  }

  function retryPicker() {
    window.history.replaceState({ ...window.history.state, [pickerRetryKey]: cropId }, '')
    window.location.reload()
  }

  function changeArea() {
    setVoiceFailure(null)
    voiceDestination.current = null
    setAreaDraft({ cropId, districtId: null })
  }

  function selectCrop(cropId: string) {
    setAreaDraft({ cropId, districtId })
    window.location.hash = '#/'
  }

  function dismissInstall() {
    if (!localDataIsCurrent()) return
    installDismissed.current = true
    setInstall(null)
    try {
      window.localStorage.setItem(installDismissedKey, '1')
    } catch { /* The banner remains dismissed in this session. */ }
  }

  function completeWelcome() {
    update({ nationalLanguageChosen: true })
    // A document reopened during setup can follow this route even with partial preferences.
    if (welcome) window.location.hash = '#/onboarding'
  }

  function renderScreen(t: ComparisonMessages) {
    const offlineLoadError = useCatalogueDefault ? t.noSavedPrices : t.errorOfflineBody
    const loadError = selectedData?.status === 'error'
      ? offline ? offlineLoadError : selectedData.invalid ? t.invalidData : t.errorBody
      : undefined

    if (isAbout) return <LazyPanel key="about" t={t} back={backToComparison}>
      <ScreenCopy t={t} language={settings.language}>{(t) => <About
        manifest={nationalEnabled ? nationalManifest : release?.manifest} national={nationalEnabled}
        selection={savedNationalSelection} {...{ offline, format, t }} language={settings.language} />}</ScreenCopy>
    </LazyPanel>
    if (isSettings) return <LazyPanel key="settings" t={t} back={backToComparison}>
      <ScreenCopy t={t} language={settings.language}>{(t) => <SettingsScreen {...{ settings, update, t }}
        onContinue={nationalEnabled && choosingLanguage ? completeWelcome : undefined} />}</ScreenCopy>
    </LazyPanel>
    if (nationalEnabled) return <LazyPanel key="national" t={t} back={backToComparison}>
      <NationalFlow {...{ settings, update, route, offline, now, currentDate, format, t }} onManifest={setNationalManifest} />
    </LazyPanel>
    if (!pilotCopy) return null
    if (isHealth) return <LazyPanel key="health" t={t} back={backToComparison}>
      <Health currentDate={currentDate} offline={offline} language={settings.language} format={format} t={pilotCopy} onCatalogue={setHealthCatalogue} />
    </LazyPanel>
    if (view === 'alerts' && !areaDraft && !(release && district && crop)) {
      return <LazyPanel key="alerts" t={t} back={backToComparison}><Alerts {...{ settings, format }} t={pilotCopy} change={changeAlert}
        previewStatus={loadError ?? (!selectedData && districtId ? t.loading : undefined)}
        retryPreview={loadError && !offline ? () => setRetry(retry + 1) : undefined} /></LazyPanel>
    }
    return selectedData?.status === 'error' ? <section className="state-panel" role="alert">
      <CircleAlert size={28} aria-hidden="true" /><h1>{t.error}</h1>
      <p>{loadError}</p>
      <div className="actions">
        <button className="button primary" onClick={() => setRetry(retry + 1)}>{t.retry}</button>
        {switchingArea && <button className="button" onClick={cancelArea}>{t.backToSaved}</button>}
      </div>
    </section> : release && district && crop ? <Today key={`${district.id}/${crop.id}`} {...{
      release, district, crop, settings, saveTrip, saveLot, changeArea, selectCrop, currentDate, now, format, t, detailId, view, changeAlert,
      focusLot: route === '#/confirm-lot',
      saved: offline || selectedData?.status === 'ready' && selectedData.saved,
      refreshFailed: attemptFailed,
      speak,
    }} />
    : !selectedData && districtId ? <div className="loading-state stack" aria-busy="true" role="status">
      <span className="sr-only">{t.loading}</span>
      <div className="skeleton skeleton-heading" /><div className="skeleton skeleton-hero" />
    </div> : <LazyPanel key={isOnboarding ? 'onboarding' : 'picker'} t={t} back={backToComparison}
      retry={isOnboarding ? undefined : retryPicker}><Onboarding key={voiceFailure ?? 'onboarding'} release={release} settings={{ ...settings, cropId, districtId }} update={updateOnboarding} t={pilotCopy}
        preferred={isOnboarding ? preferred : undefined}
        initialStep={voiceFailure ? 2 : undefined} notice={voiceFailure ? pilotCopy[voiceFailure] : undefined}
        cancel={switchingArea && !districtId && (settings.districtId || landing) ? cancelArea : undefined} /></LazyPanel>
  }

  const changeAlert = (trip: Settings['trip'], alertWhenPays: boolean) => update({ trip, alertWhenPays })

  return (
    <>
      <a className="skip-link" href="#content" onClick={(event) => {
        event.preventDefault()
        document.getElementById('content')?.focus()
      }}>{t.skip}</a>
      <header className="topbar">
        <div className="topbar-inner">
          <Logo t={t} language={settings.language} welcome={welcome} />
          <div className="top-actions">
            <button className="icon-button text-size" aria-label={`A+, ${t.textSize}`} aria-pressed={settings.textScale > 100}
              title={`${t.textSize} · ${settings.textScale}%`} onClick={() => update({
                textScale: settings.textScale === 100 ? 115 : settings.textScale === 115 ? 130 : 100,
              })}>A+</button>
            <button className="icon-button" aria-label={t.theme} aria-pressed={dark}
              onClick={() => update({ theme: dark ? 'light' : 'dark' })}>
              {dark ? <Sun size={19} aria-hidden="true" /> : <Moon size={19} aria-hidden="true" />}
            </button>
            <button className="icon-button language-button" aria-label={`${t.languageGlyph}, ${t.language}, ${t.appSettings}`}
              aria-haspopup="dialog" aria-expanded={languageMenu} onClick={() => setLanguageMenu(true)}>
              <span aria-hidden="true">{t.languageGlyph}</span>
            </button>
          </div>
        </div>
      </header>
      <main id="content" tabIndex={-1} className="page" data-welcome={welcome}>
        <div aria-live="polite" className="banners">
          <UpdateNotice t={t} />
          {offline && <p className="notice"><WifiOff size={18} aria-hidden="true" />{t.offline}</p>}
          {(storageError || (!isPublic && selectedData?.status === 'ready' && selectedData.cacheUnavailable)) && <p className="notice"><CircleAlert size={18} aria-hidden="true" />{storageError ? t.storage : t.offlineStorage}</p>}
          {pilotCopy && !isPublic && selectedData?.status === 'ready' && (selectedData.saved || attemptFailed) &&
            <div className="notice refresh-notice">
              <p>{selectedData.invalid ? pilotCopy.invalidSaved : selectedData.saved ? pilotCopy.savedQuotes : pilotCopy.updateFailed}</p>
              {!offline && <button className="button" onClick={() => setRetry(retry + 1)}>{pilotCopy.retry}</button>}
            </div>}
        </div>
        {install && <aside className="notice install-banner" aria-label={t.install}>
          <button className="button" onClick={() => {
            void install.prompt().catch(() => {})
            dismissInstall()
          }}>{t.install}</button>
          <button className="icon-button" aria-label={t.dismissInstall} onClick={dismissInstall}><X size={19} aria-hidden="true" /></button>
        </aside>}
        {comparisonCopy ? renderScreen(comparisonCopy) : <Suspense fallback={<AppLoading />}>
          <Welcome language={settings.language} stateId={restoredStateId(savedDistrictId, stateId) ?? 'mp'}
            now={now} t={t} choose={(language) => update({ language })} start={completeWelcome} />
        </Suspense>}
      </main>
      {!welcome && <BottomNav route={route} speak={nationalEnabled ? undefined : speak} speechDisabled={nationalEnabled || (isPublic && !speechCatalogue)} t={t} />}
      {languageMenu && <DetailSheet title={t.chooseLanguage} onClose={() => setLanguageMenu(false)} t={t}>
        <div className="stack compact language-menu">
          <LanguageGrid language={settings.language} choose={(language) => {
            update({ language })
            setLanguageMenu(false)
          }} t={t} availableOnly />
          <a className="button" href="#/settings" onClick={() => setLanguageMenu(false)}>{t.appSettings}</a>
        </div>
      </DetailSheet>}
      {pilotCopy && voice && <LazyPanel sheet reopen t={t} back={() => closeVoice()} onError={stopVoice}><VoiceOverlay state={voice} match={[speechMatch?.crop?.names[settings.language], speechMatch?.market?.names[settings.language]].filter(Boolean).join(' · ')}
        terms={speechMatch ? [speechMatch.crop, speechMatch.market].flatMap((choice) => choice ? Object.values(choice.names) : []) : []}
        language={settings.language} t={pilotCopy} close={() => closeVoice()} choose={useVoiceResult} fallback={() => openCropPicker()} /></LazyPanel>}
    </>
  )
}
