export type Language = 'en' | 'hi'
export type Names = Record<Language, string> & { pa?: string }
export type Coordinates = readonly [longitude: number, latitude: number]
export type DestinationMethod = 'osm_market' | 'osm_town' | 'district_fallback' | 'field_verified'

export interface GeographyAttribution {
  text: string
  url: string
  licence: string
}

export interface ReleaseShard {
  schemaVersion: 1
  releaseId: string
}

export interface Manifest extends ReleaseShard {
  arrivalDate: string
  fetchedAt: string
  sourceUpdatedAt: string | null
  configRevision: string
  captureSha256?: string
  cataloguePath: string
  basePath: string
}

export interface District {
  id: string
  stateId: string
  names: Names
  searchAliases?: readonly string[]
  anchor: Coordinates | null
  neighbourIds: readonly string[]
}

export interface Vehicle {
  id: string
  names: Names
  ratePerVehicleKm: number | null
  source: string | null
  asOf: string | null
}

export interface Catalogue extends ReleaseShard {
  states: readonly { id: string; sourceLabel: string; names: Names }[]
  crops: readonly { id: string; sourceLabel: string; names: Names; stateIds: readonly string[] }[]
  districts: readonly District[]
  vehicles: readonly Vehicle[]
  boundaryPath: string
  rulesPath: string
  defaults?: { districtId?: string; cropId?: string; rankableMandis?: number }
  geographyAttribution?: GeographyAttribution | null
  districtComparisons?: true
}

export interface Market {
  id: string
  sourceTuple: readonly [state: string, district: string, market: string]
  displayDistrictId: string | null
  names: Names
  searchAliases?: readonly string[]
  cropIds: readonly string[]
  channel: string | null
  gate: Coordinates | null
  verifiedOn: string | null
  feePct: number | null
  feeSource: string | null
  feeAsOf: string | null
}

export interface MarketShard extends ReleaseShard {
  markets: readonly Market[]
}

export interface Route {
  marketId: string
  oneWayKm: number | null
  method: 'road' | 'estimated' | 'unknown'
  asOf: string | null
  destinationMethod?: DestinationMethod
}

export interface RouteShard extends ReleaseShard {
  districtId: string
  anchor: Coordinates | null
  routes: readonly Route[]
}

export interface Lot {
  variety: string
  grade: string
}

export interface Quote extends Lot {
  marketId: string
  arrivalDate?: string
  carriedForward?: true
  fetchedAt?: string
  min: number
  modal: number
  max: number
  flags: readonly string[]
}

interface CarriedQuote extends Quote {
  arrivalDate: string
  carriedForward: true
  fetchedAt: string
}

export interface QuoteShard extends ReleaseShard {
  stateId: string
  cropId: string
  arrivalDate: string
  availableCropIds?: readonly string[]
  lastQuoteDate?: string | null
  quotes: readonly Quote[]
  carriedQuotes?: readonly CarriedQuote[]
}

export interface Boundaries extends ReleaseShard {
  type: 'FeatureCollection'
  features: readonly {
    type: 'Feature'
    properties: { districtId: string }
    geometry: { type: 'Polygon'; coordinates: readonly (readonly Coordinates[])[] }
  }[]
}

export interface Rules extends ReleaseShard {
  validatedRoutes: readonly (Lot & {
    districtId: string
    baselineId: string
    marketId: string
    cropId: string
    validatedOn: string
    validThrough: string
    latestArrivalIST: string
  })[]
  directionEnabled: boolean
  deadbandPct: number
  minDaysPerWeek: number
}

export interface ReleaseBundle {
  manifest: Manifest
  catalogue: Catalogue
  boundaries: Boundaries
  rules: Rules
  markets: Readonly<Record<string, MarketShard>>
  routes: Readonly<Record<string, RouteShard>>
  quotes: readonly QuoteShard[]
}

export interface HistoryDay {
  date: string
  min: number | null
  modal: number | null
  max: number | null
}

export interface HistoryShard extends ReleaseShard {
  marketId: string
  stateId: string
  cropId: string
  throughDate: string
  series: readonly (Lot & { days: readonly HistoryDay[] })[]
}

export interface Capture {
  releaseId: string
  arrivalDate: string
  fetchedAt: string
}

export interface Attempt {
  attemptedAt: string
  targetDate: string
  status: 'ok' | 'empty' | 'partial' | 'failed'
  reason: string | null
  expectedRows: number | null
  receivedRows: number | null
  sourceUpdatedAt: string | null
  nextAttemptAt: string
}

export interface HealthReport extends Attempt {
  schemaVersion: 1
  lastComplete: Capture | null
  carriedForwardQuotes?: number
  quality: { raw: number; screened: number; excluded: number; reasons: Record<string, number> } | null
  coverage: readonly {
    stateId: string; cropId: string; markets: number; groups: number; matchedQuotes: number; positiveLocalPairs: number
  }[]
  missingDates: readonly string[]
}

export interface V2Shard {
  schemaVersion: 2
  releaseId: string
}

export interface V2Day {
  date: string
  dayStatus: 'so_far' | 'final'
  finalizedAt: string | null
  historicalReceiptId: string | null
}

export interface V2Manifest extends V2Shard {
  configRevision: string
  basePath: string
  cataloguePath: string
  arrivalDate: string
  fetchedAt: string
  days: readonly V2Day[]
}

export interface V2Catalogue extends V2Shard {
  configRevision: string
  states: readonly (Pick<District, 'id' | 'names'> & {
    lgdCode: string
    kind: 'state' | 'ut'
    sourceLabels: readonly string[]
    hasComparison: boolean
    hasGross: boolean
    hasPolygons: boolean
  })[]
  vehicles: readonly Vehicle[]
  rules: Pick<Rules, 'directionEnabled' | 'deadbandPct' | 'minDaysPerWeek'>
  anchorsPath: 'geography/anchors.json'
}

export interface V2State extends V2Shard {
  stateId: string
  districts: readonly (Pick<District, 'id' | 'names'> & { searchAliases: readonly string[] })[]
  marketIds: readonly string[]
  crops: readonly (Pick<Catalogue['crops'][number], 'id' | 'names' | 'sourceLabel'> & {
    searchAliases: readonly string[]
    category: string
    reportingMarkets: number
    hasQuotes: boolean
    hasHistoryDirectory: boolean
  })[]
}

export interface V2District extends V2Shard {
  stateId: string
  districtId: string
  anchor: Coordinates | null
  anchorSource?: 'nominatim' | 'osm'
  neighbourIds: readonly string[]
  markets: readonly (Omit<Market, 'channel' | 'displayDistrictId' | 'searchAliases'> & {
    channel: 'wholesale'
    displayDistrictId: string
    searchAliases: readonly string[]
    reviewReason: string | null
  })[]
  routes: readonly (Omit<Route, 'destinationMethod'> & {
    destinationMethod: DestinationMethod | null
    source: string | null
    reason: string | null
  })[]
  availability: readonly {
    cropId: string
    fresh: number
    carried: number
    lastQuoteDate: string | null
    comparableLots: number
  }[]
  validatedRoutes: Rules['validatedRoutes']
}

export interface V2Receipt {
  id: string
  date: string
  fetchedAt: string
  source: 'daily' | 'historical'
}

export type V2QuoteRow = readonly [
  marketId: string, variety: string, grade: string,
  min: number, modal: number, max: number, receipt: number, flags: readonly string[],
]

export interface V2Observation extends Lot {
  marketId: string
  min: number
  modal: number
  max: number
  flags: readonly string[]
  arrivalDate: string
  fetchedAt: string
  dayStatus: V2Day['dayStatus']
  carriedForward: boolean
  dailyOnly: boolean
  source: V2Receipt['source']
  receiptId: string
}

export type V2HistoryReference = readonly [
  firstMarketId: string, lastMarketId: string, partId: string,
  splitLot: readonly [variety: string, grade: string] | null,
]

export interface V2Pair extends V2Shard {
  stateId: string
  cropId: string
}

export interface V2Quotes extends V2Pair {
  receipts: readonly V2Receipt[]
  rows: readonly V2QuoteRow[]
  history: readonly V2HistoryReference[]
}

export interface V2HistoryDirectory extends V2Pair {
  parts: readonly V2HistoryReference[]
}

export interface V2HistoryPart extends V2Pair {
  partId: string
  receipts: readonly V2Receipt[]
  lots: readonly (Lot & {
    marketId: string
    points: readonly (readonly [dayOffset: number, min: number, modal: number, max: number, receipt: number])[]
  })[]
}

export interface V2GrossIndex extends V2Shard {
  stateId: string
  marketIds: readonly string[]
  crops: readonly (Pick<V2State['crops'][number], 'id' | 'names' | 'sourceLabel' | 'category'> & {
    parts: readonly { id: string; marketRefs: readonly number[] }[]
  })[]
}

export interface V2GrossPart extends V2Pair {
  partId: string
  markets: readonly {
    id: string
    names: Names
    sourceTuple: Market['sourceTuple']
    districtId: string | null
    channel: 'wholesale' | 'other' | null
    reason: 'district_unknown' | 'channel_unverified' | 'comparison_unavailable'
  }[]
  receipts: readonly V2Receipt[]
  rows: readonly V2QuoteRow[]
}

export interface V2Anchors extends V2Shard {
  districts: readonly {
    stateId: string
    districtId: string
    names: Names
    anchor: Coordinates
  }[]
}

export interface V2Polygons extends V2Shard {
  stateId: string
  attribution: GeographyAttribution
  type: Boundaries['type']
  features: Boundaries['features']
}

export interface V2Health {
  schemaVersion: 2
  lastComplete: Capture | null
  dueSlot: { scheduledAt: string; status: 'pending' | 'ok' | 'late' | 'failed' }
  feeds: readonly {
    source: V2Receipt['source']
    targetDate: string
    checkedAt: string
    status: 'awaiting_final' | 'ok' | 'empty' | 'partial' | 'failed' | 'unchanged'
  }[]
  incidents: readonly string[]
}

export interface V2ReleaseHealth extends V2Health {
  releaseId: string
  days: readonly V2Day[]
  reportingStates: number
  reportingMarkets: number
}

export interface V2StateHealth extends V2Shard {
  droppedGates?: number
  stateId: string
  reportingMarkets: number
  crops: readonly { cropId: string; reportingMarkets: number; rows: number }[]
  exclusions: readonly { sourceLabel: string; reason: string; rows: number }[]
}
