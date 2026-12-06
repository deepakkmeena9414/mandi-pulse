import type { Boundaries, Coordinates, V2Anchors } from './contracts'

function ringContains([x, y]: Coordinates, ring: readonly Coordinates[]) {
  let inside = false
  for (let index = 1; index < ring.length; index++) {
    const [x1, y1] = ring[index - 1]!
    const [x2, y2] = ring[index]!
    const cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
    if (Math.abs(cross) < 1e-10 && x >= Math.min(x1, x2) && x <= Math.max(x1, x2)
      && y >= Math.min(y1, y2) && y <= Math.max(y1, y2)) return 'edge'
    if ((y1 > y) !== (y2 > y) && x < (x2 - x1) * (y - y1) / (y2 - y1) + x1) inside = !inside
  }
  return inside ? 'inside' : 'outside'
}

function edgeWithinAccuracy(ring: readonly Coordinates[], [longitude, latitude]: Coordinates,
  metresPerLongitude: number, metresPerLatitude: number, accuracyMetres: number) {
  for (let index = 1; index < ring.length; index++) {
    const [lon1, lat1] = ring[index - 1]!
    const [lon2, lat2] = ring[index]!
    const x = (lon1 - longitude) * metresPerLongitude
    const y = (lat1 - latitude) * metresPerLatitude
    const dx = (lon2 - lon1) * metresPerLongitude
    const dy = (lat2 - lat1) * metresPerLatitude
    const lengthSquared = dx * dx + dy * dy
    const fraction = lengthSquared === 0 ? 0 : Math.max(0, Math.min(1, -(x * dx + y * dy) / lengthSquared))
    if (Math.hypot(x + fraction * dx, y + fraction * dy) <= accuracyMetres) return true
  }
  return false
}

export function resolveDistrict(boundaries: Boundaries, point: Coordinates, accuracyMetres = 0) {
  const result = polygonDistrict(boundaries.features, point, accuracyMetres)
  return result.kind === 'match' ? result.id : null
}

function polygonDistrict(features: Boundaries['features'], point: Coordinates, accuracyMetres: number,
  deduplicate = false): { kind: 'uncertain' | 'outside' } | { kind: 'match'; id: string } {
  const [longitude, latitude] = point
  if (!Number.isFinite(accuracyMetres) || accuracyMetres < 0
    || !Number.isFinite(longitude) || Math.abs(longitude) > 180
    || !Number.isFinite(latitude) || Math.abs(latitude) > 90) return { kind: 'uncertain' }

  // Lower bounds on metres per degree over the accuracy area give a conservative distance to each edge.
  const metresPerLatitude = 6_330_000 * Math.PI / 180
  const farthestLatitude = Math.abs(latitude) + accuracyMetres / metresPerLatitude
  const metresPerLongitude = metresPerLatitude * Math.cos(farthestLatitude * Math.PI / 180)
  if (accuracyMetres > 0 && (farthestLatitude >= 90
    || Math.abs(longitude) + accuracyMetres / metresPerLongitude >= 180)) return { kind: 'uncertain' }

  const matches = []
  for (const { properties, geometry } of features) {
    const [exterior, ...holes] = geometry.coordinates
    if (!exterior) continue
    const rings = [exterior, ...holes]
    if (accuracyMetres > 0 && rings.some((ring) =>
      edgeWithinAccuracy(ring, point, metresPerLongitude, metresPerLatitude, accuracyMetres),
    )) return { kind: 'uncertain' }
    const sides = rings.map((ring) => ringContains(point, ring))
    if (sides.includes('edge')) return { kind: 'uncertain' }
    if (sides[0] === 'inside' && !sides.slice(1).includes('inside')) matches.push(properties.districtId)
  }
  const ids = deduplicate ? [...new Set(matches)] : matches
  if (ids.length === 1) return { kind: 'match', id: ids[0]! }
  return { kind: ids.length ? 'uncertain' : 'outside' }
}


export type DistrictChoice = Pick<V2Anchors['districts'][number], 'districtId' | 'stateId' | 'names'>
export type LocationFailure = 'locationPoor' | 'locationEdge' | 'locationNone' |
  'locationDenied' | 'locationTimeout' | 'locationUnavailable'
export type DistrictSuggestion = { choices: DistrictChoice[]; polygon: boolean } | { reason: LocationFailure }

const radians = Math.PI / 180
function straightLineKm([lon, lat]: Coordinates, [otherLon, otherLat]: Coordinates) {
  const haversine = Math.sin((otherLat - lat) * radians / 2) ** 2 +
    Math.cos(lat * radians) * Math.cos(otherLat * radians) * Math.sin((otherLon - lon) * radians / 2) ** 2
  return 12_742 * Math.asin(Math.min(1, Math.sqrt(haversine)))
}

export type LocationFix = Pick<GeolocationCoordinates, 'longitude' | 'latitude' | 'accuracy'>

function accurateFix(fix: LocationFix | null) {
  if (!fix) return false
  const { longitude, latitude, accuracy } = fix
  return Number.isFinite(accuracy) && accuracy >= 0 && accuracy <= 1_000 &&
    Number.isFinite(longitude) && Math.abs(longitude) <= 180 &&
    Number.isFinite(latitude) && Math.abs(latitude) <= 90
}

type Coverage = readonly { districts: readonly DistrictChoice[]; features: Boundaries['features'] }[]

function polygonChoice({ longitude, latitude, accuracy }: LocationFix, coverage: Coverage): DistrictSuggestion | undefined {
  const matches: DistrictChoice[] = []
  for (const { districts, features } of coverage) {
    const result = polygonDistrict(features, [longitude, latitude], accuracy, true)
    if (result.kind === 'uncertain') return { reason: 'locationEdge' }
    if (result.kind === 'match') {
      const district = districts.find(({ districtId }) => districtId === result.id)
      if (district) matches.push(district)
    }
  }
  if (matches.length > 1) return { reason: 'locationEdge' }
  return matches.length === 1 ? { choices: matches, polygon: true } : undefined
}

function resolveCoverage(fix: LocationFix | null, coverage: Coverage): DistrictSuggestion | undefined {
  return fix ? polygonChoice(fix, coverage) : { reason: 'locationUnavailable' }
}

/** A padded anchor envelope screens out distant polygon shards before downloading geometry. */
export function polygonCandidateStates({ longitude, latitude, accuracy }: LocationFix,
  { districts }: V2Anchors, stateIds: readonly string[]) {
  const latitudePadding = (150 + accuracy / 1000) / 110
  const longitudePadding = latitudePadding / Math.cos(latitude * radians)
  return stateIds.filter((stateId) => {
    const anchors = districts.filter((district) => district.stateId === stateId).map(({ anchor }) => anchor)
    const longitudes = anchors.map(([lon]) => lon)
    const latitudes = anchors.map(([, lat]) => lat)
    return longitude >= Math.min(...longitudes) - longitudePadding && longitude <= Math.max(...longitudes) + longitudePadding &&
      latitude >= Math.min(...latitudes) - latitudePadding && latitude <= Math.max(...latitudes) + latitudePadding
  })
}

function anchorChoices({ longitude, latitude }: LocationFix, { districts }: V2Anchors): DistrictSuggestion {
  const choices = districts.map(({ anchor, ...district }) => ({ district, km: straightLineKm([longitude, latitude], anchor) }))
    .filter(({ km }) => km <= 60)
    .sort((a, b) => a.km - b.km || compareIds(a.district.districtId, b.district.districtId)
      || compareIds(a.district.stateId, b.district.stateId))
    .slice(0, 5).map(({ district }) => district)
  return choices.length ? { choices, polygon: false } : { reason: 'locationNone' }
}

export async function suggestDistricts(
  currentFix: () => LocationFix | null,
  loadCoverage: () => Promise<Coverage>,
  loadAnchors: () => Promise<V2Anchors>,
): Promise<DistrictSuggestion> {
  // Keep the fix in the caller's clearable slot. Fetch callbacks receive no fix
  // and neither primitive coordinates nor distance arrays survive a pending load.
  if (!accurateFix(currentFix())) return { reason: 'locationPoor' }
  try {
    const coverage = await loadCoverage()
    const polygon = resolveCoverage(currentFix(), coverage)
    if (polygon) return polygon
    const anchors = await loadAnchors()
    const fix = currentFix()
    return fix ? anchorChoices(fix, anchors) : { reason: 'locationUnavailable' }
  } catch {
    return { reason: 'locationUnavailable' }
  }
}

export function compareIds(first: string, second: string) {
  return first < second ? -1 : first > second ? 1 : 0
}
