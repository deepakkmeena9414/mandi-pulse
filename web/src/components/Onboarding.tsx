import './Onboarding.css'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { LocateFixed, MapPin, Search } from 'lucide-react'
import type { ReleaseBundle } from '../lib/contracts'
import type { Settings } from '../lib/settings'
import { resolveDistrict } from '../lib/resolve-district'
import { SeparatedText } from './Sep'
import { LanguageGrid } from './LanguageGrid'
import { PanelBoundary } from './LazyPanel'
import type { Messages } from '../i18n/en'

const CropIcon = lazy(() => import('./CropIcon').then(({ CropIcon }) => ({ default: CropIcon })))

interface Props {
  release: ReleaseBundle | null
  settings: Settings
  update: (patch: Partial<Settings>) => void
  t: Messages
  preferred?: { cropId: string; districtId: string }
  initialStep?: number
  notice?: string
  cancel?: () => void
}

export function Onboarding({ release, settings, update, t, preferred, initialStep, notice, cancel }: Props) {
  const { language } = settings
  const cropId = settings.cropId ?? preferred?.cropId
  const [step, setStep] = useState(initialStep ?? (settings.cropId ? 2 : 1))
  const [search, setSearch] = useState('')
  const [gps, setGps] = useState<'idle' | 'pending' | 'failed'>('idle')
  const request = useRef(0)
  const heading = useRef<HTMLHeadingElement>(null)
  const districtSearch = useRef<HTMLInputElement>(null)
  const [moved, setMoved] = useState(settings.cropId !== null || initialStep !== undefined)
  useEffect(() => {
    if (moved) heading.current?.focus()
  }, [step, moved])
  useEffect(() => {
    if (gps === 'failed') districtSearch.current?.focus()
  }, [gps])
  useEffect(() => () => { request.current++ }, [])

  function changeStep(next: number) {
    request.current++
    setGps('idle')
    setSearch('')
    setMoved(true)
    setStep(next)
  }

  const crops = release?.catalogue.crops ?? []
  const districts = release?.catalogue.districts ?? []
  const crop = crops.find(({ id }) => id === cropId)
  const availableDistricts = districts.filter(({ stateId }) => crop?.stateIds.includes(stateId))
  const preferredState = availableDistricts.find(({ id }) => id === preferred?.districtId)?.stateId
  const states = [...(release?.catalogue.states ?? [])].sort((a, b) =>
    Number(b.id === preferredState) - Number(a.id === preferredState))
  const query = search.trim().normalize().toLocaleLowerCase()
  const matches = (values: string[]) => values.some((value) =>
    value.normalize().toLocaleLowerCase().includes(query))
  const filteredCrops = crops.filter(({ names, sourceLabel }) => matches([...Object.values(names), sourceLabel]))
  const filteredDistricts = availableDistricts.filter(({ names, searchAliases = [] }) => matches([...Object.values(names), ...searchAliases]))
    .sort((a, b) => Number(b.id === preferred?.districtId) - Number(a.id === preferred?.districtId))

  function selectDistrict(districtId: string) {
    if (crop) update({ cropId: crop.id, districtId })
  }

  function locate() {
    const activeRequest = ++request.current
    setGps('pending')
    const fallback = () => {
      if (activeRequest === request.current) setGps('failed')
    }
    if (!navigator.geolocation || !release) {
      fallback()
      return
    }
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      if (activeRequest !== request.current) return
      const districtId = resolveDistrict(release.boundaries, [coords.longitude, coords.latitude], coords.accuracy)
      if (districtId && availableDistricts.some(({ id }) => id === districtId)) selectDistrict(districtId)
      else fallback()
    }, fallback, { timeout: 8_000, maximumAge: 0 })
  }

  const searchLabel = step === 2 ? t.searchCrop : t.searchDistrict
  const searchBox = (
    <div className="search-row">
      <label className="search-box">
        <Search size={18} aria-hidden="true" />
        <span className="sr-only">{searchLabel}</span>
        <input ref={step === 3 ? districtSearch : undefined} type="search" value={search}
          placeholder={searchLabel} onChange={(event) => setSearch(event.target.value)} />
      </label>
      {search && <button className="button" onClick={() => setSearch('')}>{t.clear}</button>}
    </div>
  )

  return (
    <section className="onboarding stack">
      <div className="step-header">
        <p className="eyebrow">{t.step} {step} {t.of} 3</p>
        <div className="step-track" aria-hidden="true">
          {[1, 2, 3].map((number) => <span key={number} data-complete={number <= step} />)}
        </div>
      </div>
      <div>
        <h1 ref={heading} tabIndex={-1}>{[t.chooseLanguage, t.chooseCrop, t.chooseDistrict][step - 1]}</h1>
        <p className="lede">{[t.languageIntro, t.cropIntro, t.districtIntro][step - 1]}</p>
      </div>
      {step === 1 && <>
        <LanguageGrid language={language} choose={(choice) => update({ language: choice })} t={t} />
        <button className="button primary full" onClick={() => changeStep(2)}>{t.next}</button>
        <p className="meta"><SeparatedText text={t.languageTrust} /></p>
      </>}
      {step === 2 && <>
        {notice && <p className="notice" role="status">{notice}</p>}
        {release ? <>
          {searchBox}
          {filteredCrops.length ? <div className="tile-grid crops">
            {filteredCrops.map(({ id, names }) => (
              <button className="tile" key={id} aria-pressed={cropId === id} onClick={() => update({ cropId: id })}>
                <PanelBoundary fallback={null}>
                  <Suspense fallback={<span className="crop-icon-placeholder" aria-hidden="true" />}><CropIcon cropId={id} /></Suspense>
                </PanelBoundary>{names[language]}
              </button>
            ))}
          </div> : <p role="status">{t.noMatches}</p>}
        </> : <div className="skeleton" role="status" aria-busy="true"><span className="sr-only">{t.loading}</span></div>}
        <div className="actions">
          <button className="button" onClick={() => changeStep(1)}>{t.back}</button>
            <button className="button primary" disabled={!crop} onClick={() => changeStep(3)}>{t.next}</button>
        </div>
      </>}
      {step === 3 && <>
        <div className="location-panel">
          <button className="button primary full" onClick={locate} aria-disabled={gps === 'pending'}
            disabled={gps === 'pending'}><LocateFixed size={19} aria-hidden="true" />{gps === 'pending' ? t.finding : t.location}</button>
          <p className="meta">{t.gpsPrivate} {t.demoGps}</p>
          {gps === 'failed' && <p role="status" className="notice">{t.locationFallback}</p>}
        </div>
        <div className="stack compact">
          <h2 className="section-title">{t.districtList}</h2>
          {searchBox}
          {filteredDistricts.length === 0 && <p role="status">{t.noMatches}</p>}
          {states.map((state) => {
            const group = filteredDistricts.filter(({ stateId }) => stateId === state.id)
            return group.length > 0 && (
              <div key={state.id} className="stack compact">
                <h3 className="eyebrow">{state.names[language]}</h3>
                {group.map(({ id, names }) =>
                  <button className="button district-choice" key={id} onClick={() => selectDistrict(id)}>
                    <MapPin size={18} aria-hidden="true" />{names[language]}
                  </button>,
                )}
              </div>
            )
          })}
        </div>
        <button className="button" onClick={() => changeStep(2)}>{t.back}</button>
      </>}
      {cancel && <button className="button" onClick={cancel}>{t.backToSaved}</button>}
    </section>
  )
}
