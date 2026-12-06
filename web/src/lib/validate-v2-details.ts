import { shiftDate } from './calendar'
import type {
  V2Anchors, V2Catalogue, V2GrossIndex, V2GrossPart, V2HistoryDirectory, V2HistoryPart, V2HistoryReference,
  V2Manifest, V2Polygons, V2ReleaseHealth, V2State, V2StateHealth,
} from './contracts'
import { id, publishedChecks as checks, record, requireValid } from './published-checks'
import { count, crop, dayFields, daysMatch, healthFields, observations, owner, pair,
  quoteRow, receiptFields, shape, shard, validateHealthDetails, verifyHistoryReferences, verifyReceipts,
  historyRef, healthMatches } from './validate-v2'

const { coordinates, httpsUrl, identity, integer, list, literal, lot, names, nullable, numeric, prices, string, tuple, unique } = checks

export function historyDirectory(value: unknown, pointer: V2Manifest, index: V2State, cropId: string) {
  const result = shard<V2HistoryDirectory>(value, pointer, { ...pair(index.stateId, cropId), parts: list(historyRef) })
  requireValid(result.parts.length > 0)
  verifyHistoryReferences(result.parts, new Set(index.marketIds))
  return result.parts
}

export function historyPart(value: unknown, pointer: V2Manifest, index: V2State, cropId: string,
  partId: string, refs: readonly V2HistoryReference[]) {
  const result = shard<V2HistoryPart>(value, pointer, {
    ...pair(index.stateId, cropId), partId: literal(partId), receipts: list(shape(receiptFields)),
    lots: list(shape({ ...lot, marketId: id, points: list(tuple(integer(0, 29), numeric(0), numeric(100), numeric(100), count)) })),
  })
  verifyReceipts(result.receipts, pointer)
  const marketIds = new Set(index.marketIds)
  const matches = ([first, last, , split]: V2HistoryReference, item: V2HistoryPart['lots'][number]) =>
    first <= item.marketId && item.marketId <= last && (!split || (split[0] === item.variety && split[1] === item.grade))
  unique(result.lots, ({ marketId, variety, grade }) => JSON.stringify([marketId, variety, grade]))
  const packedMarkets = new Set(result.lots.map(({ marketId }) => marketId))
  requireValid(result.lots.length && refs.every((ref) => ref[3]
    ? result.lots.some((item) => matches(ref, item))
    : packedMarkets.has(ref[0]) && packedMarkets.has(ref[1])))
  requireValid(result.lots.every((item) => marketIds.has(item.marketId) && refs.some((ref) => matches(ref, item)) &&
    item.points.length > 0 && item.points.every(([offset, min, modal, max, receipt], index) =>
      prices({ min, modal, max }) && (index === 0 || offset > item.points[index - 1]![0]) &&
      result.receipts[receipt]?.date === shiftDate(pointer.arrivalDate, offset - 29))))
  return result
}

export function grossIndex(value: unknown, pointer: V2Manifest, stateId: string) {
  const result = record(value) && Object.hasOwn(value, 'marketIds')
    ? shard<V2GrossIndex>(value, pointer, {
      ...owner(stateId), marketIds: list(id),
      crops: list(shape({ ...crop, parts: list(shape({ id, marketRefs: list(count) })) })),
    })
    : unpackLegacyGrossIndex(value, pointer, stateId)
  unique(result.crops, ({ id }) => id)
  unique(result.marketIds, (marketId) => marketId)
  requireValid(result.crops.length && result.marketIds.length)
  const used = new Set<number>()
  for (const item of result.crops) {
    requireValid(item.parts.length)
    unique(item.parts, ({ id }) => id)
    for (const { marketRefs } of item.parts) {
      requireValid(marketRefs.length > 0 && new Set(marketRefs).size === marketRefs.length)
      for (const ref of marketRefs) {
        requireValid(ref < result.marketIds.length)
        used.add(ref)
      }
    }
  }
  requireValid(used.size === result.marketIds.length)
  return result
}

function unpackLegacyGrossIndex(value: unknown, pointer: V2Manifest, stateId: string): V2GrossIndex {
  type LegacyCrop = Omit<V2GrossIndex['crops'][number], 'parts'> & {
    parts: { id: string; marketIds: string[] }[]
  }
  const legacy = shard<Omit<V2GrossIndex, 'marketIds' | 'crops'> & { crops: LegacyCrop[] }>(value, pointer, {
    ...owner(stateId), crops: list(shape({ ...crop, parts: list(shape({ id, marketIds: list(id) })) })),
  })
  const marketIds = [...new Set(legacy.crops.flatMap(({ parts }) => parts.flatMap((part) => part.marketIds)))].sort()
  const positions = new Map(marketIds.map((id, index) => [id, index]))
  return {
    ...legacy, marketIds,
    crops: legacy.crops.map((item) => ({
      ...item, parts: item.parts.map(({ id, marketIds }) => ({
        id, marketRefs: marketIds.map((marketId) => positions.get(marketId)!),
      })),
    })),
  }
}

export function grossPart(value: unknown, pointer: V2Manifest, state: V2Catalogue['states'][number], cropId: string,
  partId: string, marketIds: ReadonlySet<string>) {
  const result = shard<V2GrossPart>(value, pointer, {
    ...pair(state.id, cropId), partId: literal(partId), receipts: list(shape(receiptFields)), rows: list(quoteRow),
    markets: list(shape({
      ...identity, sourceTuple: tuple(string, string, string), districtId: nullable(id),
      channel: nullable(literal('wholesale', 'other')),
      reason: literal('district_unknown', 'channel_unverified', 'comparison_unavailable'),
    })),
  })
  unique(result.markets, ({ id }) => id)
  requireValid(result.markets.length === marketIds.size && result.markets.every((market) => marketIds.has(market.id) &&
    state.sourceLabels.includes(market.sourceTuple[0]) && (market.districtId === null) === (market.reason === 'district_unknown')))
  const rows = observations(result, pointer, marketIds)
  requireValid(new Set(rows.map(({ marketId }) => marketId)).size === marketIds.size)
  return { document: result, observations: rows }
}

export function anchors(value: unknown, pointer: V2Manifest, catalogue: V2Catalogue) {
  const result = shard<V2Anchors>(value, pointer, {
    districts: list(shape({ stateId: id, districtId: id, names, anchor: coordinates })),
  })
  const states = new Set(catalogue.states.map(({ id }) => id))
  requireValid(result.districts.every(({ stateId }) => states.has(stateId)))
  unique(result.districts, ({ stateId, districtId }) => `${stateId}/${districtId}`)
  return result
}

export function polygons(value: unknown, pointer: V2Manifest, index: V2State) {
  const result = shard<V2Polygons>(value, pointer, {
    ...owner(index.stateId), type: literal('FeatureCollection'),
    attribution: shape({ text: string, licence: string, url: httpsUrl }),
    features: list(shape({
      type: literal('Feature'), properties: shape({ districtId: id }),
      geometry: shape({ type: literal('Polygon'), coordinates: list(list(coordinates)) }),
    })),
  })
  const districts = new Set(index.districts.map(({ id }) => id))
  requireValid(result.features.length && result.features.every(({ properties, geometry }) =>
    districts.has(properties.districtId) && geometry.coordinates.length &&
    geometry.coordinates.every((ring) => ring.length >= 4 && ring[0]?.[0] === ring.at(-1)?.[0] && ring[0]?.[1] === ring.at(-1)?.[1])))
  return result
}

export function releaseHealth(value: unknown, pointer: V2Manifest) {
  const result = shard<V2ReleaseHealth>(value, pointer, {
    ...healthFields, days: list(shape(dayFields)), reportingStates: integer(0, 36), reportingMarkets: count,
  })
  validateHealthDetails(result)
  requireValid(healthMatches(result, pointer) && daysMatch(result.days, pointer.days))
  return result
}

export function stateHealth(value: unknown, pointer: V2Manifest, index: V2State) {
  const result = shard<V2StateHealth>(value, pointer, {
    ...owner(index.stateId), reportingMarkets: count,
    ...(record(value) && Object.hasOwn(value, 'droppedGates') ? { droppedGates: count } : {}),
    crops: list(shape({ cropId: id, reportingMarkets: count, rows: count })),
    exclusions: list(shape({ sourceLabel: string, reason: id, rows: count })),
  })
  const crops = new Set(index.crops.map(({ id }) => id))
  unique(result.crops, ({ cropId }) => cropId)
  unique(result.exclusions, ({ sourceLabel, reason }) => JSON.stringify([sourceLabel, reason]))
  requireValid(result.crops.every(({ cropId, reportingMarkets, rows }) => crops.has(cropId) &&
    reportingMarkets <= result.reportingMarkets && reportingMarkets <= rows))
  return result
}
