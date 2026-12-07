import { Activity, Bell, House, Map, Mic } from 'lucide-react'
import type { WelcomeMessages as Messages } from '../i18n/welcome'

export function BottomNav({ route, speak, speechDisabled, hideSpeech, t }: { route: string; speak: () => void; speechDisabled: boolean; hideSpeech: boolean; t: Messages }) {
  const current = route.endsWith('?from=map') ? '#/map'
    : !route || route === '#/confirm-lot' || route === '#/ranked' || route.startsWith('#/mandi/') ? '#/' : route
  const links = [
    { route: '#/', label: t.today, Icon: House },
    { route: '#/map', label: t.mapTab, Icon: Map },
    { route: '#/alerts', label: t.alertsTab, Icon: Bell },
    { route: '#/health', label: t.dataNav, Icon: Activity },
  ]
  return (
    <nav className="bottom-nav" data-voice={!hideSpeech} aria-label={t.siteNavigation}>
      {links.map(({ route: target, label, Icon }, index) => {
        const active = current === target
        return <div className="nav-slot" key={target}>
          {index === 2 && !hideSpeech && <button type="button" className="nav-item nav-mic" onClick={speak} disabled={speechDisabled}>
            <span className="mic-haldi"><Mic size={27} aria-hidden="true" /></span>{t.speak}
          </button>}
          <a className="nav-item" href={target} aria-current={active ? 'page' : undefined}>
            <span className="nav-pill"><Icon size={24} aria-hidden="true" /></span>{label}
          </a>
        </div>
      })}
    </nav>
  )
}
