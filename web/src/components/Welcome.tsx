import { useEffect, useRef, useState } from 'react'
import { cachedManifest } from '../lib/cached-region'
import { greeting } from '../lib/greeting'
import type { Language } from '../lib/contracts'
import type { WelcomeMessages } from '../i18n/welcome'
import { afterComparisonPaint } from '../lib/after-paint'
import { PlaceBand } from './PlaceBand'
import { Dawn } from './Dawn'
import { LanguageGrid } from './LanguageGrid'
import './Welcome.css'

const [states, englishPlaces, hindiPlaces] = __WELCOME_PLACES__

export default function Welcome({ language, stateId, now, t, choose, start }: {
  language: Language; stateId: string; now: number; t: WelcomeMessages
  choose: (language: Language) => void; start: () => void
}) {
  const hi = language === 'hi'
  const heading = useRef<HTMLHeadingElement>(null)
  const sample = useRef<HTMLElement>(null)
  const [enabled, setEnabled] = useState(false)
  const place = (hi ? hindiPlaces : englishPlaces).split('\n')[states.split(' ').indexOf(stateId)]
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    return afterComparisonPaint(sample.current!, () => {
      // Gate the optional import without keeping a generation or manifest alive.
      void cachedManifest().then((hit) => setEnabled(!!hit))
    })
  }, [])
  return <section className="welcome">
    <header className="welcome-intro">
      <PlaceBand stateId={stateId} language={language} enabled={enabled} cacheOnly={cachedManifest}
        placeLabel={place ? <span className="chip welcome-place">{place}</span> : null}>
        <p className="meta">{greeting(now, language)}</p>
        <h1 ref={heading} tabIndex={-1}>{hi ? 'आपकी फसल, आपकी मेहनत का दाम।' : 'Your harvest. A fair price.'}</h1>
        <p>{hi ? 'निकलने से पहले देख लें, भाड़ा और मंडी शुल्क कटने पर किस मंडी से कितने रुपये घर ला सकते हैं।'
          : 'Before you set out, compare what you could bring home after freight and fees.'}</p>
      </PlaceBand>
    </header>
    <section ref={sample} className="hero welcome-sample" data-sunrise="true">
      <div className="hero-tag">{hi ? 'तुलना का नमूना' : 'Sample comparison'} · <time dateTime="2026-12-07">{hi ? '7 दिसंबर 2026' : '7 Dec 2026'}</time></div>
      <div className="hero-summary"><h2>{hi ? 'बड़नगर मंडी' : 'Badnagar Mandi'}</h2><Dawn /></div>
      <strong className="hero-money amount">₹91,592</strong>
      <p>{hi ? '20 क्विंटल सोयाबीन · भाड़ा और शुल्क काटकर' : '20 quintals of soybean · after freight and fees'}</p>
      <p>{hi ? 'सबसे पास की शामिल उज्जैन मंडी से ₹2,120 ज़्यादा' : '₹2,120 more than Ujjain Mandi, the nearest covered mandi'}</p>
    </section>
    <div className="welcome-setup stack compact">
      <h2>{t.chooseLanguage}</h2>
      <LanguageGrid language={language} choose={choose} t={t} availableOnly />
      <button className="button primary full" onClick={start}>{t.next}</button>
      <p className="meta">{t.languageTrust}</p>
    </div>
    <a className="button welcome-data" href="#/health">{t.dataNav}</a>
  </section>
}
