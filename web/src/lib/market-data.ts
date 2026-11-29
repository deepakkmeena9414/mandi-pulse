import type { Boundaries, Coordinates, District, FixtureRelease, Lot } from './contracts'

const istDate = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit',
})

export function todayInIst(date = new Date()) {
  const parts = istDate.formatToParts(date)
  return ['year', 'month', 'day'].map((field) => parts.find(({ type }) => type === field)?.value).join('-')
}

export function sameLot(first: Lot, second: Lot) {
  return first.variety === second.variety && first.grade === second.grade
}

export function lotKey(lot: Lot) {
  return JSON.stringify([lot.variety, lot.grade])
}

export function districtMarkets(release: FixtureRelease, district: District, cropId: string) {
  const localIds = new Set([district.id, ...district.neighbourIds.filter((id) =>
    release.catalogue.districts.some((item) => item.id === id && item.stateId === district.stateId),
  )])
  return (release.markets[district.stateId]?.markets ?? []).filter((market) =>
    market.channel === 'wholesale' && localIds.has(market.displayDistrictId) && market.cropIds.includes(cropId),
  )
}

export function lotOptions(quotes: readonly Lot[]) {
  const groups = new Map<string, { lot: Lot; count: number }>()
  for (const { variety, grade } of quotes) {
    const lot = { variety, grade }
    const key = lotKey(lot)
    groups.set(key, { lot, count: (groups.get(key)?.count ?? 0) + 1 })
  }
  return [...groups.values()].sort((a, b) => {
    const first = lotKey(a.lot)
    const second = lotKey(b.lot)
    return b.count - a.count || (first < second ? -1 : first > second ? 1 : 0)
  }).map(({ lot }) => lot)
}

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
  const [longitude, latitude] = point
  if (!Number.isFinite(accuracyMetres) || accuracyMetres < 0
    || !Number.isFinite(longitude) || Math.abs(longitude) > 180
    || !Number.isFinite(latitude) || Math.abs(latitude) > 90) return null

  // Lower bounds on metres per degree over the accuracy area give a conservative distance to each edge.
  const metresPerLatitude = 6_330_000 * Math.PI / 180
  const farthestLatitude = Math.abs(latitude) + accuracyMetres / metresPerLatitude
  const metresPerLongitude = metresPerLatitude * Math.cos(farthestLatitude * Math.PI / 180)
  if (accuracyMetres > 0 && (farthestLatitude >= 90
    || Math.abs(longitude) + accuracyMetres / metresPerLongitude >= 180)) return null

  const matches = []
  for (const { properties, geometry } of boundaries.features) {
    const [exterior, ...holes] = geometry.coordinates
    if (!exterior) continue
    const rings = [exterior, ...holes]
    if (accuracyMetres > 0 && rings.some((ring) =>
      edgeWithinAccuracy(ring, point, metresPerLongitude, metresPerLatitude, accuracyMetres),
    )) return null
    const sides = rings.map((ring) => ringContains(point, ring))
    if (sides.includes('edge')) return null
    if (sides[0] === 'inside' && !sides.slice(1).includes('inside')) matches.push(properties.districtId)
  }
  return matches.length === 1 ? matches[0] ?? null : null
}

export async function loadFixture(): Promise<FixtureRelease> {
  const { release } = await import('../../fixtures/nov-29')
  const shards = [release.catalogue, release.boundaries, release.rules,
    ...Object.values(release.markets), ...Object.values(release.routes), ...release.quotes]
  if (release.manifest.schemaVersion !== 1 || shards.some((shard) =>
    shard.schemaVersion !== 1 || shard.releaseId !== release.manifest.releaseId,
  ) || release.quotes.some((shard) => shard.arrivalDate !== release.manifest.arrivalDate)) {
    throw new Error('Incompatible fixture release')
  }
  return release
}
