export type Language = 'en' | 'hi'
export type Names = Record<Language, string> & { pa?: string }
export type Coordinates = readonly [longitude: number, latitude: number]

export interface ReleaseShard {
  schemaVersion: 1
  releaseId: string
}

export interface Manifest extends ReleaseShard {
  arrivalDate: string
  fetchedAt: string
  sourceUpdatedAt: string | null
  configRevision: string
  cataloguePath: string
  basePath: string
}

export interface District {
  id: string
  stateId: string
  names: Names
  anchor: Coordinates | null
  neighbourIds: readonly string[]
}

export interface Vehicle {
  id: string
  names: Names
  ratePerVehicleKm: number | null
  source: string
  asOf: string | null
}

export interface Catalogue extends ReleaseShard {
  states: readonly { id: string; sourceLabel: string; names: Names }[]
  crops: readonly { id: string; sourceLabel: string; names: Names; stateIds: readonly string[] }[]
  districts: readonly District[]
  vehicles: readonly Vehicle[]
  boundaryPath: string
  rulesPath: string
}

export interface Market {
  id: string
  sourceTuple: readonly [state: string, district: string, market: string]
  displayDistrictId: string
  names: Names
  cropIds: readonly string[]
  channel: string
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
  min: number
  modal: number
  max: number
  flags: readonly string[]
}

export interface QuoteShard extends ReleaseShard {
  stateId: string
  cropId: string
  arrivalDate: string
  quotes: readonly Quote[]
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

export interface FixtureRelease {
  manifest: Manifest
  catalogue: Catalogue
  boundaries: Boundaries
  rules: Rules
  markets: Readonly<Record<string, MarketShard>>
  routes: Readonly<Record<string, RouteShard>>
  quotes: readonly QuoteShard[]
}
