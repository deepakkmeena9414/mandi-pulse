import english from '../art/lockup-en.svg?no-inline'
import hindi from '../art/lockup-hi.svg?no-inline'
import type { Language } from '../lib/contracts'
import type { WelcomeMessages as Messages } from '../i18n/welcome'

export function Logo({ t, language, welcome }: { t: Messages; language: Language; welcome: boolean }) {
  return <a className="logo" href="#/" aria-label={t.brand}>
    {welcome ? <><img width="40" height="40" src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" /><b>{t.brand}</b></>
      : <img width="172" height="40" src={language === 'hi' ? hindi : english} alt={t.brand} />}
  </a>
}
