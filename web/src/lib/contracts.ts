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
