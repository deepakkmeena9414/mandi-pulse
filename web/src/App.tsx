import { lazy, Suspense, useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { CircleAlert, Languages, Moon, Sprout, Sun, WifiOff } from 'lucide-react'
import { en } from './i18n/en'
import { hi } from './i18n/hi'
import type { ReleaseBundle } from './lib/contracts'
import { formatters } from './lib/format'
import { todayInIst } from './lib/market-data'
import { loadBundle, loadHealth, supportedSelection } from './lib/published'
import type { Selection } from './lib/published'
import { defaultSelection } from './lib/pilot-example'
import { InvalidBundle } from './lib/validate'
import { loadSettings, saveSettings } from './lib/settings'
import type { Settings } from './lib/settings'
import { Onboarding } from './components/Onboarding'
import { Today } from './components/Today'

const Health = lazy(() => import('./components/Health').then(({ Health }) => ({ default: Health })))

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
  const [data, setData] = useState<DataState | null>(null)
  const [retry, setRetry] = useState(0)
  const [attemptFailed, setAttemptFailed] = useState(false)
  const [install, setInstall] = useState<InstallPrompt | null>(null)
  const isHealth = route === '#/health'
  const detailId = /^#\/mandi\/([a-z0-9_-]+)$/.exec(route)?.[1]
  const { cropId, districtId } = areaDraft ?? (landing ? defaultSelection : settings)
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

  useEffect(() => {
    const changeRoute = () => setRoute(window.location.hash)
    const offerInstall = (event: Event) => {
      event.preventDefault()
      setInstall(event as InstallPrompt)
    }
    window.addEventListener('hashchange', changeRoute)
    window.addEventListener('beforeinstallprompt', offerInstall)
    return () => {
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
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    document.title = t.brand
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#111613' : '#F7F8F6')
  }, [settings.language, dark, t.brand])

  const selectedData = data?.key === key ? data : null
  const release = selectedData?.status === 'ready' ? selectedData.release : null
  const crop = release?.catalogue.crops.find(({ id }) => id === cropId)
  const district = release?.catalogue.districts.find(({ id, stateId }) => id === districtId && crop?.stateIds.includes(stateId))

  function saveTrip(trip: Settings['trip']) {
    update({ trip, cropId, districtId })
    setLanding(false)
  }

  function saveLot(lot: Settings['lot']) {
    update({ lot, cropId, districtId })
    setLanding(false)
  }

  function updateOnboarding(patch: Partial<Settings>) {
    if (areaDraft && (patch.cropId || patch.districtId)) {
      setAreaDraft({ ...areaDraft, ...patch })
    } else {
      if (patch.cropId || patch.districtId) setLanding(false)
      update(patch)
    }
  }

  function changeArea() {
    setAreaDraft({ cropId, districtId: null })
  }

  return (
    <>
      <a className="skip-link" href="#content" onClick={(event) => {
        event.preventDefault()
        document.getElementById('content')?.focus()
      }}>{t.skip}</a>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand"><span className="brand-mark"><Sprout size={22} aria-hidden="true" /></span>{t.brand}</div>
          <div className="top-actions">
            <button className="button language-button" aria-label={`${t.language} · ${settings.language === 'en' ? t.hindi : t.english}`}
              onClick={() => update({ language: settings.language === 'en' ? 'hi' : 'en' })}>
              <Languages size={17} aria-hidden="true" />
              <span lang={settings.language === 'en' ? 'hi' : 'en'}>{settings.language === 'en' ? t.hindi : t.english}</span>
            </button>
            <button className="icon-button" aria-label={t.theme} aria-pressed={dark}
              onClick={() => update({ theme: dark ? 'light' : 'dark' })}>
              {dark ? <Sun size={19} aria-hidden="true" /> : <Moon size={19} aria-hidden="true" />}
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
        {isHealth ? <Suspense fallback={<p role="status">{t.loading}</p>}>
          <Health currentDate={currentDate} offline={offline} language={settings.language} format={format} t={t} />
        </Suspense>
          : selectedData?.status === 'error' ? <section className="state-panel" role="alert">
            <CircleAlert size={28} aria-hidden="true" /><h1>{t.error}</h1>
            <p>{offline ? t.errorOfflineBody : selectedData.invalid ? t.invalidData : t.errorBody}</p>
            <div className="actions">
              <button className="button primary" onClick={() => setRetry(retry + 1)}>{t.retry}</button>
              {switchingArea && <button className="button" onClick={() => setAreaDraft(null)}>{t.backToSaved}</button>}
            </div>
          </section> : release && district && crop ? <Today key={`${district.id}/${crop.id}`} {...{
            release, district, crop, settings, saveTrip, saveLot, changeArea, currentDate, format, t, detailId,
          }} />
          : !selectedData && districtId ? <div className="loading-state stack" aria-busy="true" role="status">
            <span className="sr-only">{t.loading}</span>
            <div className="skeleton skeleton-heading" /><div className="skeleton skeleton-hero" />
            <div className="skeleton" /><div className="skeleton" />
          </div> : <Onboarding release={release} settings={areaDraft ? { ...settings, ...areaDraft } : settings} update={updateOnboarding} t={t} />}
        <nav className="page-links" aria-label={t.siteNavigation}>
          <a className="button" href={isHealth ? '#/' : '#/health'}>{isHealth ? t.backToToday : t.health}</a>
          {install ? <button className="button" onClick={() => { void install.prompt(); setInstall(null) }}>{t.install}</button>
            : <details><summary>{t.install}</summary><p className="meta">{t.installInstructions}</p></details>}
        </nav>
      </main>
    </>
  )
}
