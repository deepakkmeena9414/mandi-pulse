import { lazy, Suspense } from 'react'
import type { ReactNode } from 'react'
import type { Language } from '../lib/contracts'
import { AfterPaint } from './AfterPaint'
import { PanelBoundary } from './LazyPanel'

const RegionArt = lazy(() => import('./RegionArt'))

export function PlaceBand({ children, stateId, language, enabled = true, cachedPlace }: {
  children: ReactNode
  stateId: string
  language: Language
  enabled?: boolean
  cachedPlace?: string
}) {
  return <div className="place-band">
    <div className="place-heading">{children}</div>
    {__REGION_ART__ && <AfterPaint className="place-slot" enabled={enabled} idle>
      <PanelBoundary fallback={null}><Suspense fallback={null}>
        <RegionArt stateId={stateId} language={language} cachedPlace={cachedPlace} />
      </Suspense></PanelBoundary>
    </AfterPaint>}
  </div>
}
