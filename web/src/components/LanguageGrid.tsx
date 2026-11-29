import { Check } from 'lucide-react'
import { languages } from '../i18n/en'
import type { Messages } from '../i18n/en'
import type { Language } from '../lib/contracts'

export function LanguageGrid({ language, choose, t }: { language: Language; choose: (language: Language) => void; t: Messages }) {
  return (
    <div className="language-grid" role="group" aria-label={t.chooseLanguage}>
      {languages.map(([code, name, english]) => {
        const enabled = code === 'hi' || code === 'en'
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
