import { shiftDate, trailingDates } from './calendar'
import type {
  Boundaries, Catalogue, HealthReport, HistoryShard, Manifest, MarketShard, QuoteShard, RouteShard, Rules,
} from './contracts'

import { id, publishedChecks, record, requireValid } from './published-checks'
import type { Fields } from './published-checks'

export { id, InvalidBundle, record, requireValid } from './published-checks'

const { shape, list, nullable, literal, string, httpsUrl, numeric, integer, count, date, timestamp, tuple,
  coordinates, identity, place, lot, prices, validate, unique } = publishedChecks
const version = literal(1)
const labelled = { ...identity, sourceLabel: string }

function shard<T>(value: unknown, release: Manifest, fields: Fields): T {
  return validate<T>(value, { schemaVersion: version, releaseId: literal(release.releaseId), ...fields })
}

export function manifest(value: unknown) {
  const result = validate<Manifest>(value, {
    schemaVersion: version, releaseId: id, arrivalDate: date, fetchedAt: timestamp, sourceUpdatedAt: nullable(timestamp),
    configRevision: id, basePath: string, cataloguePath: string,
  })
  requireValid(result.basePath === `data/v1/r/${result.releaseId}/` && result.cataloguePath === `${result.basePath}catalogue.json`)
  return result
}

export function catalogue(value: unknown, release: Manifest) {
  const result = shard<Catalogue>(value, release, {
    states: list(shape(labelled)),
    crops: list(shape({ ...labelled, stateIds: list(id) })),
    districts: list((value) => place(value) && shape({ stateId: id, anchor: nullable(coordinates), neighbourIds: list(id) })(value)),
    vehicles: list(shape({ ...identity, ratePerVehicleKm: nullable(numeric(0)), source: nullable(string), asOf: nullable(date) })),
    rulesPath: literal('rules.json'), boundaryPath: literal('boundaries.geojson', 'boundaries.json'),
  })
  for (const group of [result.states, result.crops, result.districts, result.vehicles]) unique<{ id: string }>(group, (item) => item.id)
  const states = new Set(result.states.map(({ id }) => id))
  const districts = new Map(result.districts.map((item) => [item.id, item.stateId]))
  requireValid(result.crops.every((crop) => crop.stateIds.every((id) => states.has(id))))
  requireValid(result.districts.every((item) => states.has(item.stateId) && item.neighbourIds.every((id) => districts.get(id) === item.stateId)))
  if (record(value) && Object.hasOwn(value, 'configRevision')) requireValid(value.configRevision === release.configRevision)
  requireValid(result.districtComparisons === undefined || result.districtComparisons === true)
  if (result.geographyAttribution !== undefined) requireValid(result.geographyAttribution === null || shape({
    text: string, licence: string, url: httpsUrl,
  })(result.geographyAttribution))
  return result
}

export function rules(value: unknown, release: Manifest) {
  return shard<Rules>(value, release, {
    directionEnabled: literal(true, false), deadbandPct: numeric(0, 100), minDaysPerWeek: integer(1, 7),
    validatedRoutes: list(shape({
      ...lot, districtId: id, baselineId: id, marketId: id, cropId: id, validatedOn: date, validThrough: date,
      latestArrivalIST: (value) => typeof value === 'string' && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value),
    })),
  })
}

export function boundaries(value: unknown, release: Manifest, catalog: Catalogue) {
  const result = shard<Boundaries>(value, release, {
    type: literal('FeatureCollection'),
    features: list(shape({
      type: literal('Feature'), properties: shape({ districtId: id }),
      geometry: shape({ type: literal('Polygon'), coordinates: list(list(coordinates)) }),
    })),
  })
  requireValid(result.features.every((item) => catalog.districts.some(({ id }) => id === item.properties.districtId)
    && item.geometry.coordinates.length > 0 && item.geometry.coordinates.every((ring) =>
      ring.length >= 4 && ring[0]?.[0] === ring.at(-1)?.[0] && ring[0]?.[1] === ring.at(-1)?.[1])))
  return result
}

export function markets(value: unknown, release: Manifest, stateId: string, catalog: Catalogue) {
  const result = shard<MarketShard>(value, release, { markets: list((value) => place(value) && shape({
    sourceTuple: tuple(string, string, string), displayDistrictId: nullable(id), cropIds: list(id),
    channel: nullable(string), gate: nullable(coordinates), verifiedOn: nullable(date),
    feePct: nullable(numeric(0, 100)), feeSource: nullable(string), feeAsOf: nullable(date),
  })(value)) })
  const state = catalog.states.find(({ id }) => id === stateId)
  requireValid(state && result.markets.every((market) => market.sourceTuple[0] === state.sourceLabel &&
    (market.displayDistrictId === null || catalog.districts.some(({ id, stateId: owner }) => id === market.displayDistrictId && owner === stateId)) &&
    market.cropIds.every((id) => catalog.crops.some((crop) => crop.id === id && crop.stateIds.includes(stateId)))))
  unique(result.markets, ({ id }) => id)
  return result
}

export function routes(value: unknown, release: Manifest, districtId: string, marketIds: ReadonlySet<string>) {
  const result = shard<RouteShard>(value, release, {
    districtId: literal(districtId), anchor: nullable(coordinates),
    routes: list(shape({ marketId: id, oneWayKm: nullable(numeric(0)), method: literal('road', 'estimated', 'unknown'), asOf: nullable(date) })),
  })
  unique(result.routes, ({ marketId }) => marketId)
  requireValid(result.routes.every((route) => marketIds.has(route.marketId) && (route.method === 'unknown') === (route.oneWayKm === null)))
  requireValid(result.routes.every(({ destinationMethod }) => destinationMethod === undefined ||
    literal('osm_market', 'osm_town', 'district_fallback', 'field_verified')(destinationMethod)))
  return result
}

export function quotes(value: unknown, release: Manifest, stateId: string, cropId: string, marketIds: ReadonlySet<string>) {
  const oldestCarryDate = shiftDate(release.arrivalDate, -7)
  const quoteFields = shape({ ...lot, marketId: (value) => id(value) && marketIds.has(value), flags: list(string) })
  const result = shard<QuoteShard>(value, release, {
    stateId: literal(stateId), cropId: literal(cropId), arrivalDate: literal(release.arrivalDate),
    quotes: list((value) => record(value) && quoteFields(value) && prices(value) &&
      value.carriedForward === undefined && value.arrivalDate === undefined && value.fetchedAt === undefined),
  })
  requireValid(result.carriedQuotes === undefined || list((value) => record(value) && quoteFields(value) && prices(value) &&
    value.carriedForward === true && date(value.arrivalDate) && value.arrivalDate >= oldestCarryDate &&
    value.arrivalDate < release.arrivalDate && timestamp(value.fetchedAt))(result.carriedQuotes))
  requireValid(result.availableCropIds === undefined || list(id)(result.availableCropIds))
  requireValid(result.lastQuoteDate == null || (date(result.lastQuoteDate) && result.lastQuoteDate <= release.arrivalDate))
  unique([...result.quotes, ...(result.carriedQuotes ?? [])],
    ({ marketId, variety, grade }) => JSON.stringify([marketId, variety, grade]))
  return result
}

export function history(value: unknown, release: Manifest, stateId: string, cropId: string, marketId: string) {
  const days = trailingDates(release.arrivalDate)
  const result = shard<HistoryShard>(value, release, {
    stateId: literal(stateId), cropId: literal(cropId), marketId: literal(marketId), throughDate: literal(release.arrivalDate),
    series: list(shape({ ...lot, days: list((value) => shape({ date })(value) &&
      (prices(value) || shape({ min: literal(null), modal: literal(null), max: literal(null) })(value))) })),
  })
  unique(result.series, ({ variety, grade }) => JSON.stringify([variety, grade]))
  requireValid(result.series.every((series) => series.days.length === days.length &&
    series.days.every(({ date }, index) => date === days[index])))
  return result
}

export function health(value: unknown) {
  const result = validate<HealthReport>(value, {
    schemaVersion: version, attemptedAt: timestamp, targetDate: date, status: literal('ok', 'empty', 'partial', 'failed'),
    reason: nullable(string), expectedRows: nullable(count), receivedRows: nullable(count), sourceUpdatedAt: nullable(timestamp),
    nextAttemptAt: timestamp, lastComplete: nullable(shape({ releaseId: id, arrivalDate: date, fetchedAt: timestamp })),
    quality: nullable(shape({ raw: count, screened: count, excluded: count, reasons: (value) => record(value) && Object.values(value).every(count) })),
    coverage: list(shape({ stateId: id, cropId: id, markets: count, groups: count, matchedQuotes: count, positiveLocalPairs: count })),
    missingDates: list(date),
  })
  requireValid(result.carriedForwardQuotes === undefined || count(result.carriedForwardQuotes))
  if (result.lastComplete) {
    requireValid(record(value) && (!Object.hasOwn(value, 'releaseId') || value.releaseId === result.lastComplete.releaseId) &&
      value.qualityReleaseId === result.lastComplete.releaseId && value.coverageReleaseId === result.lastComplete.releaseId &&
      result.quality && result.quality.raw === result.quality.screened + result.quality.excluded)
  } else requireValid(result.quality === null && !result.coverage.length)
  unique(result.coverage, ({ stateId, cropId }) => `${stateId}/${cropId}`)
  return result
}
