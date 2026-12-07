import { shiftDate } from './calendar'
import type {
  V2Catalogue, V2Day, V2District, V2Health, V2HistoryReference, V2Manifest, V2Observation, V2QuoteRow,
  V2Quotes, V2Receipt, V2State,
} from './contracts'
import { todayInIst } from './market-data'
import { id, InvalidBundle, publishedChecks as checks, record, requireValid } from './published-checks'

const {
  list, nullable, literal, string, numeric, integer, date, tuple,
  coordinates, identity, lot, unique,
} = checks
type Fields = Parameters<typeof checks.shape>[0]

export const shape = (fields: Fields) => (value: unknown) =>
  record(value) && Object.keys(value).length === Object.keys(fields).length && checks.shape(fields)(value)

function validate<T>(value: unknown, fields: Fields) {
  requireValid(shape(fields)(value))
  return value as T
}

const timestamp = (value: unknown) => checks.timestamp(value) && typeof value === 'string' &&
  /^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?Z$/.test(value)
const chronological = (value: string) => {
  const [seconds, fraction] = value.slice(0, -1).split('.')
  return seconds + (fraction ?? '').padEnd(6, '0')
}
export const count = integer(0, Number.MAX_SAFE_INTEGER)
const bool = literal(true, false)
const schemaVersion = literal(2)
const source = literal('daily', 'historical')
const checksum = (value: unknown) => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value)
export const dayFields = { date, dayStatus: literal('so_far', 'final'), finalizedAt: nullable(timestamp), historicalReceiptId: nullable(checksum) }
export const receiptFields = { id: checksum, date, fetchedAt: timestamp, source }
export const crop = { ...identity, sourceLabel: string, category: id }
export const owner = (stateId: string) => ({ stateId: literal(stateId) })
export const pair = (stateId: string, cropId: string) => ({ ...owner(stateId), cropId: literal(cropId) })
export const ascending = (first: string, second: string) => first < second ? -1 : first > second ? 1 : 0

export type V2ErrorCode = 'invalid' | 'scope' | 'oversized' | 'retired' | 'unavailable'

export class V2LoadError extends InvalidBundle {
  constructor(readonly code: V2ErrorCode, readonly path: string) {
    super()
    this.name = 'V2LoadError'
    this.message = `Published v2 data: ${code} (${path})`
  }
}

export function checked<T>(path: string, read: () => T): T {
  try {
    return read()
  } catch (error) {
    if (error instanceof V2LoadError) throw error
    if (error instanceof InvalidBundle) throw new V2LoadError('invalid', path)
    throw error
  }
}

export function shard<T>(value: unknown, pointer: V2Manifest, fields: Parameters<typeof shape>[0]) {
  return validate<T>(value, { schemaVersion, releaseId: literal(pointer.releaseId), ...fields })
}

export function daysMatch(first: readonly V2Day[], second: readonly V2Day[]) {
  return first.length === second.length && first.every((day, index) => {
    const other = second[index]
    return other && day.date === other.date && day.dayStatus === other.dayStatus &&
      day.finalizedAt === other.finalizedAt && day.historicalReceiptId === other.historicalReceiptId
  })
}

export function manifest(value: unknown) {
  const result = validate<V2Manifest>(value, {
    schemaVersion, releaseId: checksum, configRevision: id, basePath: string, cataloguePath: string,
    arrivalDate: date, fetchedAt: timestamp, days: list(shape(dayFields)),
  })
  requireValid(result.basePath === `data/v2/r/${result.releaseId}/` &&
    result.cataloguePath === result.basePath + 'catalogue.json')
  const start = shiftDate(result.arrivalDate, -29)
  requireValid(result.days.at(-1)?.date === result.arrivalDate &&
    todayInIst(new Date(result.fetchedAt)) >= result.arrivalDate &&
    result.days.every((day, index) => {
      if (day.date < start || (index && day.date <= result.days[index - 1]!.date)) return false
      return day.dayStatus === 'final'
        ? day.finalizedAt !== null && day.historicalReceiptId !== null &&
          todayInIst(new Date(day.finalizedAt)) > day.date && chronological(day.finalizedAt) <= chronological(result.fetchedAt)
        : day.finalizedAt === null && day.historicalReceiptId === null
    }))
  return result
}

export function releaseManifest(value: unknown, pointer: V2Manifest) {
  const result = manifest(value)
  requireValid(result.releaseId === pointer.releaseId && result.configRevision === pointer.configRevision &&
    result.arrivalDate === pointer.arrivalDate && result.fetchedAt === pointer.fetchedAt && daysMatch(result.days, pointer.days))
  return result
}

export function catalogue(value: unknown, pointer: V2Manifest) {
  const result = shard<V2Catalogue>(value, pointer, {
    configRevision: literal(pointer.configRevision), anchorsPath: literal('geography/anchors.json'),
    states: list(shape({
      ...identity, lgdCode: (value) => typeof value === 'string' && /^\d{1,3}$/.test(value),
      kind: literal('state', 'ut'), sourceLabels: list(string), hasComparison: bool, hasGross: bool, hasPolygons: bool,
    })),
    vehicles: list(shape({ ...identity, ratePerVehicleKm: nullable(numeric(0)), source: nullable(string), asOf: nullable(date) })),
    rules: shape({ directionEnabled: bool, deadbandPct: numeric(0, 100), minDaysPerWeek: integer(1, 7) }),
  })
  requireValid(result.states.length > 0 && result.states.length <= 36)
  unique(result.states, ({ id }) => id)
  unique(result.states, ({ lgdCode }) => lgdCode)
  unique(result.states.flatMap(({ sourceLabels }) => sourceLabels), (label) => label)
  unique(result.vehicles, ({ id }) => id)
  return result
}

export function state(value: unknown, pointer: V2Manifest, stateId: string) {
  const result = record(value) && Object.hasOwn(value, 'packing') ? unpackState(value, pointer, stateId) : shard<V2State>(value, pointer, {
    ...owner(stateId), districts: list(shape({ ...identity, searchAliases: list(string) })), marketIds: list(id),
    crops: list(shape({ ...crop, searchAliases: list(string), reportingMarkets: count, hasQuotes: bool, hasHistoryDirectory: bool })),
  })
  unique(result.districts, ({ id }) => id)
  unique(result.marketIds, (marketId) => marketId)
  unique(result.crops, ({ id }) => id)
  requireValid(result.crops.every((item, index) => {
    const previous = result.crops[index - 1]
    return item.reportingMarkets <= result.marketIds.length && !(item.hasQuotes && item.hasHistoryDirectory) &&
      (!previous || previous.reportingMarkets > item.reportingMarkets ||
        (previous.reportingMarkets === item.reportingMarkets && ascending(previous.id, item.id) < 0))
  }))
  return result
}

function unpackState(value: unknown, pointer: V2Manifest, stateId: string): V2State {
  type PackedState = Pick<V2State, 'schemaVersion' | 'releaseId' | 'stateId'> & {
    packing: 1
    marketIds: [number, string][]
    districts: [string, string, string | null, string[] | null][]
    crops: [string, string, string | null, string | null, string, number, 0 | 1 | 2, string[] | null][]
  }
  const packed = shard<PackedState>(value, pointer, {
    ...owner(stateId), packing: literal(1), marketIds: list(tuple(count, string)),
    districts: list(tuple(id, string, nullable(string), nullable(list(string)))),
    crops: list(tuple(id, string, nullable(string), nullable(string), id, count, literal(0, 1, 2), nullable(list(string)))),
  })
  let previous = ''
  let expandedLength = 0
  const marketIds = packed.marketIds.map(([length, suffix]) => {
    requireValid(length <= previous.length)
    const marketId = previous.slice(0, length) + suffix
    expandedLength += marketId.length
    requireValid(id(marketId) && marketId > previous && expandedLength <= 64 * 1024)
    previous = marketId
    return marketId
  })
  return {
    schemaVersion: packed.schemaVersion, releaseId: packed.releaseId, stateId, marketIds,
    districts: packed.districts.map(([id, en, hi, aliases]) => ({
      id, names: { en, hi: hi ?? en }, searchAliases: aliases ?? [en],
    })),
    crops: packed.crops.map(([id, en, hi, source, category, reportingMarkets, availability, aliases]) => ({
      id, names: { en, hi: hi ?? en }, sourceLabel: source ?? en, category, reportingMarkets,
      hasQuotes: availability === 1, hasHistoryDirectory: availability === 2, searchAliases: aliases ?? [],
    })),
  }
}

const marketFields = shape({
  ...identity, sourceTuple: tuple(string, string, string), displayDistrictId: id, cropIds: list(id),
  searchAliases: list(string),
  channel: literal('wholesale'), gate: nullable(coordinates), verifiedOn: nullable(date),
  feePct: nullable(numeric(0, 100)), feeSource: nullable(string), feeAsOf: nullable(date), reviewReason: nullable(string),
})

export function district(value: unknown, pointer: V2Manifest, index: V2State, districtId: string, sourceLabels: readonly string[]) {
  const result = shard<V2District>(value, pointer, {
    ...owner(index.stateId), districtId: literal(districtId), anchor: nullable(coordinates), neighbourIds: list(id),
    ...(record(value) && Object.hasOwn(value, 'anchorSource') ? { anchorSource: literal('nominatim', 'osm') } : {}),
    markets: list(marketFields),
    routes: list(shape({
      marketId: id, oneWayKm: nullable(numeric(0)), method: literal('road', 'estimated', 'unknown'),
      asOf: nullable(date), destinationMethod: nullable(literal('osm_market', 'osm_town', 'district_fallback', 'field_verified')),
      source: nullable(string), reason: nullable(string),
    })),
    availability: list(shape({ cropId: id, fresh: count, carried: count, lastQuoteDate: nullable(date), comparableLots: count })),
    validatedRoutes: list(shape({
      ...lot, districtId: literal(districtId), baselineId: id, marketId: id, cropId: id, validatedOn: date, validThrough: date,
      latestArrivalIST: (value) => typeof value === 'string' && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value),
    })),
  })
  const stateDistrictIds = new Set(index.districts.map(({ id }) => id))
  const stateMarketIds = new Set(index.marketIds)
  const localIds = new Set([districtId, ...result.neighbourIds])
  const localMarkets = new Map(result.markets.map((market) => [market.id, market]))
  const crops = new Map(index.crops.map((item) => [item.id, item]))
  unique(result.neighbourIds, (id) => id)
  unique(result.markets, ({ id }) => id)
  unique(result.routes, ({ marketId }) => marketId)
  unique(result.availability, ({ cropId }) => cropId)
  requireValid(stateDistrictIds.has(districtId) && result.neighbourIds.every((id) => id !== districtId && stateDistrictIds.has(id)) &&
    (result.anchor !== null || (!result.anchorSource && result.neighbourIds.length === 0)) && result.routes.length === result.markets.length)
  requireValid(result.markets.every((market) => market.displayDistrictId !== null &&
    localIds.has(market.displayDistrictId) && stateMarketIds.has(market.id) && sourceLabels.includes(market.sourceTuple[0]) &&
    new Set(market.cropIds).size === market.cropIds.length && market.cropIds.every((id) => crops.has(id)) &&
    (market.feePct === null || (market.feeSource !== null && market.feeAsOf !== null))))
  requireValid(result.routes.every((route) => localMarkets.has(route.marketId) &&
    (route.method === 'unknown'
      ? route.oneWayKm === null && route.reason !== null
      : route.oneWayKm !== null && result.anchor !== null && route.asOf !== null &&
        route.source !== null && route.destinationMethod !== null &&
        (route.destinationMethod !== 'district_fallback' || (route.oneWayKm >= 1 &&
          localMarkets.get(route.marketId)?.displayDistrictId !== districtId)))))
  requireValid(result.availability.every((item) => {
    const count = item.fresh + item.carried
    return crops.has(item.cropId) && (item.lastQuoteDate === null || item.lastQuoteDate <= pointer.arrivalDate) &&
      (!count || (crops.get(item.cropId)?.hasQuotes && item.lastQuoteDate !== null &&
        result.markets.some(({ cropIds }) => cropIds.includes(item.cropId)))) &&
      item.comparableLots <= Math.floor(count / 2) &&
      (!item.fresh || item.lastQuoteDate === pointer.arrivalDate)
  }))
  const member = (marketId: string, cropId: string) => localMarkets.get(marketId)?.cropIds.includes(cropId)
  requireValid(result.validatedRoutes.every((route) => route.marketId !== route.baselineId &&
    member(route.marketId, route.cropId) && member(route.baselineId, route.cropId) && route.validatedOn <= route.validThrough))
  unique(result.validatedRoutes, ({ marketId, baselineId, cropId, variety, grade }) =>
    JSON.stringify([marketId, baselineId, cropId, variety, grade]))
  return result
}

export function verifyReceipts(receipts: readonly V2Receipt[], pointer: V2Manifest) {
  const byDate = new Map(pointer.days.map((day) => [day.date, day]))
  unique(receipts, ({ id }) => id)
  return receipts.map((receipt) => {
    const day = byDate.get(receipt.date)
    requireValid(day && todayInIst(new Date(receipt.fetchedAt)) >= receipt.date &&
      chronological(receipt.fetchedAt) <= chronological(pointer.fetchedAt) &&
      (receipt.source === 'daily' || (day.dayStatus === 'final' && day.historicalReceiptId === receipt.id &&
        todayInIst(new Date(receipt.fetchedAt)) > receipt.date &&
        day.finalizedAt !== null && chronological(receipt.fetchedAt) <= chronological(day.finalizedAt))))
    return day
  })
}

export const quoteRow = tuple(id, string, string, numeric(0), numeric(100), numeric(100), count, list(string))
export const historyRef = tuple(id, id, id, nullable(tuple(string, string)))

export function verifyHistoryReferences(refs: readonly V2HistoryReference[], marketIds: ReadonlySet<string>) {
  const prior = new Map<string, V2HistoryReference>()
  const splitLots = new Set<string>()
  let last: V2HistoryReference | undefined
  for (const ref of refs) {
    const [first, end, part, split] = ref
    requireValid(part !== 'index' && marketIds.has(first) && marketIds.has(end) && first <= end && (!split || first === end))
    const previous = prior.get(part)
    // A split part can contain several explicit lots, from the same oversized market.
    requireValid(!previous || (split && previous[3] && previous[0] === first))
    requireValid(!last || last[1] < first || (last[1] === first && last[0] === first && split && last[3]))
    if (split) {
      const key = JSON.stringify([first, ...split])
      requireValid(!splitLots.has(key))
      splitLots.add(key)
    }
    prior.set(part, ref)
    last = ref
  }
}

export function observations(document: { receipts: readonly V2Receipt[]; rows: readonly V2QuoteRow[] },
  pointer: V2Manifest, marketIds: ReadonlySet<string>): V2Observation[] {
  const days = verifyReceipts(document.receipts, pointer)
  const oldest = shiftDate(pointer.arrivalDate, -7)
  unique(document.rows, ([marketId, variety, grade]) => JSON.stringify([marketId, variety, grade]))
  requireValid(document.rows.length > 0)
  return document.rows.map(([marketId, variety, grade, min, modal, max, ref, flags]) => {
    const receipt = document.receipts[ref]
    const day = days[ref]
    requireValid(marketIds.has(marketId) && min <= modal && modal <= max && receipt && day && receipt.date >= oldest)
    return {
      marketId, variety, grade, min, modal, max, flags,
      arrivalDate: receipt.date, fetchedAt: receipt.fetchedAt, dayStatus: day.dayStatus, receiptId: receipt.id,
      source: receipt.source, carriedForward: receipt.date !== pointer.arrivalDate,
      dailyOnly: day.dayStatus === 'final' && receipt.source === 'daily',
    }
  })
}

export function quotes(value: unknown, pointer: V2Manifest, index: V2State, cropId: string) {
  const result = shard<V2Quotes>(value, pointer, {
    ...pair(index.stateId, cropId), receipts: list(shape(receiptFields)), rows: list(quoteRow), history: list(historyRef),
  })
  const marketIds = new Set(index.marketIds)
  verifyHistoryReferences(result.history, marketIds)
  return { document: result, observations: observations(result, pointer, marketIds) }
}

export const healthFields = {
  lastComplete: nullable(shape({ releaseId: checksum, arrivalDate: date, fetchedAt: timestamp })),
  dueSlot: shape({ scheduledAt: timestamp, status: literal('pending', 'ok', 'late', 'failed') }),
  feeds: list(shape({
    source, targetDate: date, checkedAt: timestamp,
    status: literal('awaiting_final', 'ok', 'empty', 'partial', 'failed', 'unchanged'),
  })),
  incidents: list(id),
}

export function validateHealthDetails(result: V2Health) {
  requireValid(result.feeds.every((feed) => todayInIst(new Date(feed.checkedAt)) >= feed.targetDate))
  unique(result.feeds, ({ source, targetDate }) => `${source}/${targetDate}`)
  unique(result.incidents, (incident) => incident)
}

export function health(value: unknown) {
  const result = validate<V2Health>(value, { schemaVersion, ...healthFields })
  validateHealthDetails(result)
  return result
}

export function healthMatches(report: V2Health, pointer: V2Manifest) {
  return report.lastComplete?.releaseId === pointer.releaseId &&
    report.lastComplete.arrivalDate === pointer.arrivalDate && report.lastComplete.fetchedAt === pointer.fetchedAt
}
