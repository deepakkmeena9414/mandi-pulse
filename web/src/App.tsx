import { lazy, Suspense, useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { CircleAlert, Moon, Sun, WifiOff, X } from 'lucide-react'
import { en } from './i18n/en'
import { hi } from './i18n/hi'
import type { Catalogue, ReleaseBundle } from './lib/contracts'
import { formatters } from './lib/format'
import { todayInIst } from './lib/market-data'
import { loadBundle, loadHealth, supportedSelection } from './lib/published'
import type { Selection } from './lib/published'
import { defaultSelection } from './lib/pilot-example'
import { InvalidBundle } from './lib/validate'
import { loadSettings, saveSettings } from './lib/settings'
import type { Settings } from './lib/settings'
import { Today } from './components/Today'
import { Logo } from './components/Logo'
import { BottomNav } from './components/BottomNav'
import { DetailSheet } from './components/DetailSheet'
import { LanguageGrid } from './components/LanguageGrid'
import type { VoiceState } from './components/VoiceOverlay'
import { matchTranscript, startRecognition } from './lib/voice'
import type { VoiceFailure } from './lib/voice'

const Health = lazy(() => import('./components/Health').then(({ Health }) => ({ default: Health })))
const Onboarding = lazy(() => import('./components/Onboarding').then(({ Onboarding }) => ({ default: Onboarding })))
const SettingsScreen = lazy(() => import('./components/SettingsScreen').then(({ SettingsScreen }) => ({ default: SettingsScreen })))
const Alerts = lazy(() => import('./components/Alerts').then(({ Alerts }) => ({ default: Alerts })))
const VoiceOverlay = lazy(() => import('./components/VoiceOverlay').then(({ VoiceOverlay }) => ({ default: VoiceOverlay })))

const installDismissedKey = 'mandi-pulse.install-dismissed'

type DataState = { key: string; status: 'error'; invalid: boolean } |
  { key: string; status: 'ready'; release: ReleaseBundle; saved: boolean; invalid?: boolean; cacheUnavailable?: boolean }

interface InstallPrompt extends Event {
  prompt: () => Promise<unknown>
}

export function App() {
  const [settings, setSettings] = useState(loadSettings)
  const latestSettings = useRef(settings)
  const [storageError, setStorageError] = useState(false)
  const [landing, setLanding] = useState(() => !settings.cropId && !settings.districtId)
  const [areaDraft, setAreaDraft] = useState<Selection | null>(null)
  const [route, setRoute] = useState(() => window.location.hash)
  const [languageMenu, setLanguageMenu] = useState(false)
  const [data, setData] = useState<DataState | null>(null)
  const [retry, setRetry] = useState(0)
  const [attemptFailed, setAttemptFailed] = useState(false)
  const [install, setInstall] = useState<InstallPrompt | null>(null)
  const installDismissed = useRef(false)
  const [voice, setVoice] = useState<VoiceState | null>(null)
  const [voiceFailure, setVoiceFailure] = useState<VoiceFailure | null>(null)
  const [healthCatalogue, setHealthCatalogue] = useState<Catalogue | null>(null)
  const stopSpeech = useRef<(() => void) | undefined>(undefined)
  const voiceDestination = useRef<string | null>(null)
  const voiceTrigger = useRef<HTMLElement | null>(null)
  const isHealth = route === '#/health'
  const isSettings = route === '#/settings' || route === '#/lang'
  const isOnboarding = route === '#/onboarding'
  const detail = /^#\/mandi\/([a-z0-9_-]+)(\?from=map)?$/.exec(route)
  const detailId = detail?.[1]
  const view = route === '#/map' || detail?.[2] ? 'map' : route === '#/alerts' ? 'alerts' : 'today'
  const screen = isHealth ? 'health' : isSettings ? 'settings' : isOnboarding ? 'onboarding' : view
  const { cropId, districtId } = areaDraft ?? (isOnboarding ? { cropId: null, districtId: null } : landing ? defaultSelection : settings)
  const switchingArea = areaDraft !== null
  const key = cropId && districtId ? `${districtId}/${cropId}` : 'catalogue'
  const [offline, setOffline] = useState(() => !navigator.onLine)
  const [now, setNow] = useState(() => Date.now())
  const currentDate = useMemo(() => todayInIst(new Date(now)), [now])
  const [systemDark, setSystemDark] = useState(() => matchMedia('(prefers-color-scheme: dark)').matches)
  const dark = settings.theme === 'dark' || (settings.theme === 'system' && systemDark)
  const t = settings.language === 'hi' ? hi : en
  const format = useMemo(() => formatters(settings.language), [settings.language])

  function update(patch: Partial<Settings>) {
    const next = { ...latestSettings.current, ...patch }
    latestSettings.current = next
    setSettings(next)
    setStorageError(!saveSettings(next))
  }

  useEffect(() => () => stopSpeech.current?.(), [])

  useEffect(() => {
    const changeRoute = () => setRoute(window.location.hash)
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

  const showBundle = useEffectEvent((selection: Selection, loadedKey: string, result: Awaited<ReturnType<typeof loadBundle>>) => {
    if (loadedKey !== key || isHealth) return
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
    setData({ key, status: 'ready', ...result })
  })

  useEffect(() => {
    if (isHealth) return
    let active = true
    const selection = cropId && districtId ? { cropId, districtId } : { cropId: null, districtId: null }
    loadBundle(selection, (snapshot) => {
      if (active) showBundle(selection, key, snapshot)
    }).then(
      (result) => {
        if (!active) return
        showBundle(selection, key, result)
        if (result.saved && offline) return
        void loadHealth().then(({ report }) => {
          if (active) setAttemptFailed(report.status !== 'ok')
        }, () => { if (active) setAttemptFailed(false) })
      },
      (error: unknown) => {
        if (active) setData((previous) => previous?.key === key && previous.status === 'ready'
          ? { ...previous, saved: true, invalid: error instanceof InvalidBundle }
          : { key, status: 'error', invalid: error instanceof InvalidBundle })
      },
    )
    return () => { active = false }
  }, [cropId, districtId, key, isHealth, offline, retry])

  useEffect(() => {
    const theme = matchMedia('(prefers-color-scheme: dark)')
    const updateTheme = (event: MediaQueryListEvent) => setSystemDark(event.matches)
    const updateConnection = () => setOffline(!navigator.onLine)
    const updateDate = () => setNow(Date.now())
    const timer = window.setInterval(updateDate, 30_000)
    theme.addEventListener('change', updateTheme)
    window.addEventListener('online', updateConnection)
    window.addEventListener('offline', updateConnection)
    window.addEventListener('focus', updateDate)
    document.addEventListener('visibilitychange', updateDate)
    return () => {
      window.clearInterval(timer)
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
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#0D1611' : '#F5F6F1')
  }, [settings.language, settings.textScale, dark, t.brand])

  useLayoutEffect(() => {
    if (document.scrollingElement) document.scrollingElement.scrollTop = 0
  }, [screen])

  const selectedData = data?.key === key ? data : null
  const release = selectedData?.status === 'ready' ? selectedData.release : null
  const crop = release?.catalogue.crops.find(({ id }) => id === cropId)
  const district = release?.catalogue.districts.find(({ id, stateId }) => id === districtId && crop?.stateIds.includes(stateId))
  const speechCatalogue = release?.catalogue ?? (isHealth ? healthCatalogue : null)

  const localDistricts = new Set(district ? [district.id, ...district.neighbourIds] : [])
  const voiceMarkets = district ? (release?.markets[district.stateId]?.markets ?? []).filter(
    (market) => market.displayDistrictId !== null && localDistricts.has(market.displayDistrictId),
  ) : []
  const speechMatch = voice?.transcript
    ? matchTranscript(voice.transcript, speechCatalogue?.crops ?? [], voiceMarkets) : null

  function closeVoice(restoreFocus = true) {
    stopSpeech.current?.()
    stopSpeech.current = undefined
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

  function changeArea() {
    setVoiceFailure(null)
    voiceDestination.current = null
    setAreaDraft({ cropId, districtId: null })
  }

  function dismissInstall() {
    installDismissed.current = true
    setInstall(null)
    try {
      window.localStorage.setItem(installDismissedKey, '1')
    } catch { /* The banner remains dismissed in this session. */ }
  }

  const loadError = selectedData?.status === 'error'
    ? offline ? t.errorOfflineBody : selectedData.invalid ? t.invalidData : t.errorBody
    : undefined
  const changeAlert = (trip: Settings['trip'], alertWhenPays: boolean) => update({ trip, alertWhenPays })

  return (
    <>
      <a className="skip-link" href="#content" onClick={(event) => {
        event.preventDefault()
        document.getElementById('content')?.focus()
      }}>{t.skip}</a>
      <header className="topbar">
        <div className="topbar-inner">
          <Logo t={t} />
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
      <main id="content" tabIndex={-1} className="page">
        <div aria-live="polite" className="banners">
          {offline && <p className="notice"><WifiOff size={18} aria-hidden="true" />{t.offline}</p>}
          {(storageError || (!isHealth && selectedData?.status === 'ready' && selectedData.cacheUnavailable)) && <p className="notice"><CircleAlert size={18} aria-hidden="true" />{storageError ? t.storage : t.offlineStorage}</p>}
          {!isHealth && selectedData?.status === 'ready' && (selectedData.saved || attemptFailed) &&
            <div className="notice refresh-notice">
              <p>{selectedData.invalid ? t.invalidSaved : selectedData.saved ? t.savedQuotes : t.updateFailed}</p>
              {!offline && <button className="button" onClick={() => setRetry(retry + 1)}>{t.retry}</button>}
            </div>}
        </div>
        {install && <aside className="notice install-banner" aria-label={t.install}>
          <button className="button" onClick={() => {
            void install.prompt().catch(() => {})
            dismissInstall()
          }}>{t.install}</button>
          <button className="icon-button" aria-label={t.dismissInstall} onClick={dismissInstall}><X size={19} aria-hidden="true" /></button>
        </aside>}
        {isHealth ? <Suspense fallback={<p role="status">{t.loading}</p>}>
          <Health currentDate={currentDate} offline={offline} language={settings.language} format={format} t={t} onCatalogue={setHealthCatalogue} />
        </Suspense>
          : isSettings ? <Suspense fallback={<p role="status">{t.loading}</p>}><SettingsScreen {...{ settings, update, t }} /></Suspense>
          : view === 'alerts' && !areaDraft && !(release && district && crop)
            ? <Suspense fallback={<p role="status">{t.loading}</p>}><Alerts {...{ settings, format, t }} change={changeAlert}
              previewStatus={loadError ?? (!selectedData && districtId ? t.loading : undefined)}
              retryPreview={loadError && !offline ? () => setRetry(retry + 1) : undefined} /></Suspense>
          : selectedData?.status === 'error' ? <section className="state-panel" role="alert">
            <CircleAlert size={28} aria-hidden="true" /><h1>{t.error}</h1>
            <p>{loadError}</p>
            <div className="actions">
              <button className="button primary" onClick={() => setRetry(retry + 1)}>{t.retry}</button>
              {switchingArea && <button className="button" onClick={cancelArea}>{t.backToSaved}</button>}
            </div>
          </section> : release && district && crop ? <Today key={`${district.id}/${crop.id}`} {...{
            release, district, crop, settings, saveTrip, saveLot, changeArea, currentDate, now, format, t, detailId, view, changeAlert,
            focusLot: route === '#/confirm-lot',
          }} />
          : !selectedData && districtId ? <div className="loading-state stack" aria-busy="true" role="status">
            <span className="sr-only">{t.loading}</span>
            <div className="skeleton skeleton-heading" /><div className="skeleton skeleton-hero" />
          </div> : <Suspense fallback={<p role="status">{t.loading}</p>}><Onboarding key={voiceFailure ?? 'onboarding'} release={release} settings={{ ...settings, cropId, districtId }} update={updateOnboarding} t={t}
              initialStep={voiceFailure ? 2 : undefined} notice={voiceFailure ? t[voiceFailure] : undefined}
              cancel={switchingArea && !districtId && (settings.districtId || landing) ? cancelArea : undefined} /></Suspense>}
      </main>
      <BottomNav route={route} speak={speak} speechDisabled={isHealth && !speechCatalogue} t={t} />
      {languageMenu && <DetailSheet title={t.chooseLanguage} onClose={() => setLanguageMenu(false)} t={t}>
        <div className="stack compact language-menu">
          <LanguageGrid language={settings.language} choose={(language) => {
            update({ language })
            setLanguageMenu(false)
          }} t={t} availableOnly />
          <a className="button" href="#/settings" onClick={() => setLanguageMenu(false)}>{t.appSettings}</a>
        </div>
      </DetailSheet>}
      {voice && <Suspense fallback={null}><VoiceOverlay state={voice} match={[speechMatch?.crop?.names[settings.language], speechMatch?.market?.names[settings.language]].filter(Boolean).join(' · ')}
        terms={speechMatch ? [speechMatch.crop, speechMatch.market].flatMap((choice) => choice ? Object.values(choice.names) : []) : []}
        language={settings.language} t={t} close={() => closeVoice()} choose={useVoiceResult} fallback={() => openCropPicker()} /></Suspense>}
    </>
  )
}
