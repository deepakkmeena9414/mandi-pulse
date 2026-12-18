import { lazy, Suspense } from 'react'
import type { ComponentProps, ReactNode } from 'react'
import { AfterPaint } from './AfterPaint'
import { PanelBoundary } from './LazyPanel'

const RegionArt = lazy(() => import('./RegionArt'))

export function PlaceBand({ children, enabled, placeLabel, ...region }: ComponentProps<typeof RegionArt> & {
  children: ReactNode
  enabled?: boolean
  placeLabel?: ReactNode
}) {
  return <div className="place-band">
    <div className="place-heading">{children}</div>
    {__REGION_ART__ && <AfterPaint className="place-slot" enabled={enabled} idle>
      <PanelBoundary fallback={null}><Suspense fallback={null}>
        <RegionArt {...region} />
      </Suspense></PanelBoundary>
    </AfterPaint>}
    {placeLabel}
  </div>
}
