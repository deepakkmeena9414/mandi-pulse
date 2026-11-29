import { useEffect, useRef, useState } from 'react'
import { CircleAlert, Languages, Moon, Sprout, Sun, WifiOff } from 'lucide-react'
import { en } from './i18n/en'
import { hi } from './i18n/hi'
import type { FixtureRelease } from './lib/contracts'
import { formatters } from './lib/format'
import { loadFixture, todayInIst } from './lib/market-data'
import { loadSettings, saveSettings } from './lib/settings'
import type { Settings } from './lib/settings'
import { Onboarding } from './components/Onboarding'
import { Today } from './components/Today'

type DataState = { status: 'loading' | 'error' } | { status: 'ready'; release: FixtureRelease }

export function App() {
  const [settings, setSettings] = useState(loadSettings)
  const latestSettings = useRef(settings)
  const [storageError, setStorageError] = useState(false)
  const [data, setData] = useState<DataState>({ status: 'loading' })
  const [offline, setOffline] = useState(() => !navigator.onLine)
  const [currentDate, setCurrentDate] = useState(() => todayInIst())
  const [systemDark, setSystemDark] = useState(() => matchMedia('(prefers-color-scheme: dark)').matches)
  const dark = settings.theme === 'dark' || (settings.theme === 'system' && systemDark)
  const t = settings.language === 'hi' ? hi : en
  const format = formatters(settings.language)

  useEffect(() => {
    let active = true
    loadFixture().then(
      (release) => { if (active) setData({ status: 'ready', release }) },
      () => { if (active) setData({ status: 'error' }) },
    )
    return () => { active = false }
  }, [])

  useEffect(() => {
    const theme = matchMedia('(prefers-color-scheme: dark)')
    const updateTheme = (event: MediaQueryListEvent) => setSystemDark(event.matches)
    const updateConnection = () => setOffline(!navigator.onLine)
    const updateDate = () => setCurrentDate(todayInIst())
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

  useEffect(() => {
    document.documentElement.lang = settings.language === 'hi' ? 'hi-IN' : 'en-IN'
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    document.title = t.brand
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#111613' : '#F7F8F6')
  }, [settings.language, dark, t.brand])

  function update(patch: Partial<Settings>) {
    const next = { ...latestSettings.current, ...patch }
    latestSettings.current = next
    setSettings(next)
    setStorageError(!saveSettings(next))
  }

  const release = data.status === 'ready' ? data.release : null
  const crop = release?.catalogue.crops.find(({ id }) => id === settings.cropId)
  const district = release?.catalogue.districts.find(({ id, stateId }) => id === settings.districtId && crop?.stateIds.includes(stateId))

  return (
    <>
      <a className="skip-link" href="#content">{t.skip}</a>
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
          {storageError && <p className="notice"><CircleAlert size={18} aria-hidden="true" />{t.storage}</p>}
        </div>
        {data.status === 'error' ? <section className="state-panel" role="alert">
          <CircleAlert size={28} aria-hidden="true" /><h1>{t.error}</h1><p>{offline ? t.errorOfflineBody : t.errorBody}</p>
          <button className="button primary" onClick={() => window.location.reload()}>{t.retry}</button>
        </section> : release && district && crop ? <Today key={`${district.id}/${crop.id}`} release={release} district={district}
          crop={crop} settings={settings} saveTrip={(trip) => update({ trip })} saveLot={(lot) => update({ lot })} changeArea={() => update({ districtId: null })}
          currentDate={currentDate} format={format} t={t} />
          : data.status === 'loading' && settings.districtId ? <div className="loading-state stack" aria-busy="true" role="status">
            <span className="sr-only">{t.loading}</span>
            <div className="skeleton skeleton-heading" /><div className="skeleton skeleton-hero" />
            <div className="skeleton" /><div className="skeleton" />
          </div> : <Onboarding release={release} settings={settings} update={update} t={t} />}
      </main>
    </>
  )
}
