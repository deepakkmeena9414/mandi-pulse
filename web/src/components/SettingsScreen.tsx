import { Moon, Sun } from 'lucide-react'
import { useEffect, useRef } from 'react'
import type { Settings } from '../lib/settings'
import type { Messages } from '../i18n/en'
import { LanguageGrid } from './LanguageGrid'

export function SettingsScreen({ settings, update, dark, t }: {
  settings: Settings; update: (settings: Partial<Settings>) => void; dark: boolean; t: Messages
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [])
  return <section className="settings-screen stack">
    <header className="screen-heading">
      <p className="eyebrow" lang="en">{settings.language === 'hi' ? t.languagePrompt : null}</p>
      <h1 tabIndex={-1} ref={heading}>{t.chooseLanguage}</h1>
    </header>
    <LanguageGrid language={settings.language} choose={(language) => update({ language })} t={t} />
    <a className="button primary full language-next" href="#/">{t.next}</a>
    <div className="settings-links">
      <button className="button" onClick={() => update({ theme: dark ? 'light' : 'dark' })} aria-pressed={dark}>
        {dark ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}{t.theme}
      </button>
      <a className="button" href="#/onboarding">{t.onboarding}</a>
      <a className="button" href="#/health">{t.health}</a>
    </div>
  </section>
}
