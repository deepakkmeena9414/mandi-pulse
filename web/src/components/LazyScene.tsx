import { lazy, Suspense } from 'react'
import type { ComponentProps } from 'react'
import { PanelBoundary } from './LazyPanel'

const Scene = lazy(() => import('./Scene'))

export function LazyScene(props: ComponentProps<typeof Scene>) {
  return <PanelBoundary fallback={null}><Suspense fallback={null}><Scene {...props} /></Suspense></PanelBoundary>
}
