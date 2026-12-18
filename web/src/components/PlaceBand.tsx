import { lazy, Suspense } from 'react'
import type { ReactNode } from 'react'
import type { CachedManifest } from '../lib/cached-region'
import type { Language } from '../lib/contracts'
import { AfterPaint } from './AfterPaint'
import { PanelBoundary } from './LazyPanel'

const RegionArt = lazy(() => import('./RegionArt'))

export function PlaceBand({ children, stateId, language, enabled, cacheOnly, placeLabel }: {
  children: ReactNode
  stateId: string
  language: Language
  enabled?: boolean
  cacheOnly?: CachedManifest
  placeLabel?: ReactNode
}) {
  return <div className="place-band">
    <div className="place-heading">{children}</div>
    {__REGION_ART__ && <AfterPaint className="place-slot" enabled={enabled} idle>
      <PanelBoundary fallback={null}><Suspense fallback={null}>
        <RegionArt stateId={stateId} language={language} cacheOnly={cacheOnly} />
      </Suspense></PanelBoundary>
    </AfterPaint>}
    {placeLabel}
  </div>
}
