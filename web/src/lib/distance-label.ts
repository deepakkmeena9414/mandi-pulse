import type { ComparisonMessages as Messages } from '../i18n/en-comparison'
import type { Route } from './contracts'

export function distanceLabel(route: Route | undefined, manualKm: number | undefined, example: boolean, t: Messages) {
  if (manualKm !== undefined) return t.manual
  if (route?.oneWayKm == null) return t.enterDistance
  if (example) return t.exampleDistance
  if (route.method === 'estimated') {
    if (route.destinationMethod === 'osm_town') return t.estimatedToTown
    if (route.destinationMethod === 'district_fallback') return t.estimatedToDistrict
  }
  return t[route.method]
}
