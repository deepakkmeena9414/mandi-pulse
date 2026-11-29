import { Activity, Bell, House, Map, Mic } from 'lucide-react'
import type { Messages } from '../i18n/en'

export function BottomNav({ route, speak, t }: { route: string; speak: () => void; t: Messages }) {
  const links = [
    { route: '#/', label: t.today, Icon: House },
    { route: '#/map', label: t.mapTab, Icon: Map },
    { route: '#/alerts', label: t.alertsTab, Icon: Bell },
    { route: '#/settings', label: t.language, Icon: Activity },
  ]
  return (
    <nav className="bottom-nav" aria-label={t.siteNavigation}>
      {links.map(({ route: target, label, Icon }, index) => {
        const active = route === target || (target === '#/' && (!route || route.startsWith('#/mandi/')))
          || (target === '#/settings' && ['#/health', '#/onboarding'].includes(route))
        return <div className="nav-slot" key={target}>
          {index === 2 && <button type="button" className="nav-item nav-mic" onClick={speak}>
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
