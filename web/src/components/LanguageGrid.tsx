import { Check } from 'lucide-react'
import { languages } from '../i18n/languages'
import type { WelcomeMessages as Messages } from '../i18n/welcome'
import type { Language } from '../lib/contracts'

export function LanguageGrid({ language, choose, t, availableOnly = false }: {
  language: Language; choose: (language: Language) => void; t: Messages; availableOnly?: boolean
}) {
  return (
    <div className="language-grid" role="group" aria-label={t.chooseLanguage}>
      {languages.map(([code, name, english]) => {
        const enabled = code === 'hi' || code === 'en'
        if (!enabled && availableOnly) return null
        const selected = code === language
        return <button key={code} className="language-tile" disabled={!enabled} aria-pressed={selected}
          onClick={() => { if (enabled) choose(code) }}>
          <span><b lang={code}>{name}</b><small lang="en">{english}</small>
            {!enabled && <small className="language-soon">{t.comingSoon}</small>}
          </span>
          <span className="language-check" aria-hidden="true">{selected && <Check size={15} strokeWidth={3} />}</span>
        </button>
      })}
    </div>
  )
}
