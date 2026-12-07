import './SettingsScreen.css'
import { useEffect, useRef } from 'react'
import type { Settings } from '../lib/settings'
import type { Messages } from '../i18n/en'
import { LanguageGrid } from './LanguageGrid'

export function SettingsScreen({ settings, update, t, onContinue }: {
  settings: Settings; update: (settings: Partial<Settings>) => void; t: Messages; onContinue?: () => void
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [])
  const hi = settings.language === 'hi'
  const themes = hi ? ['हल्की', 'गहरी', 'फ़ोन जैसी'] : ['Light', 'Dark', 'Match phone']
  return <section className="settings-screen stack">
    <header className="screen-heading">
      <p className="eyebrow" lang="en">{settings.language === 'hi' ? t.languagePrompt : null}</p>
      <h1 tabIndex={-1} ref={heading}>{t.chooseLanguage}</h1>
    </header>
    <LanguageGrid language={settings.language} choose={(language) => update({ language })} t={t} />
    <a className="button primary full language-next" href="#/" onClick={onContinue}>{t.next}</a>
    <div className="settings-links">
      <a className="button" href="#/onboarding">{t.onboarding}</a>
      <a className="button" href="#/health">{t.health}</a>
      <a className="button" href="#/about">{t.about}</a>
    </div>
    <section className="state-panel stack compact">
      <h2>{hi ? 'स्क्रीन का रंग' : 'Display theme'}</h2>
      <div className="actions">
        {(['light', 'dark', 'system'] as const).map((theme, index) => <button className="button" key={theme}
          aria-pressed={settings.theme === theme} onClick={() => update({ theme })}>{themes[index]}</button>)}
      </div>
    </section>
    <section className="state-panel stack compact">
      <h2>{t.install}</h2>
      <p>{t.installSafari}</p>
      <p>{t.installOther}</p>
    </section>
  </section>
}
