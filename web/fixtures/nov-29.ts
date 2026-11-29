import type { Coordinates, FixtureRelease, Market, Quote } from '../src/lib/contracts'

const revision = { schemaVersion: 1, releaseId: 'fixture-2026-11-29' } as const
const arrivalDate = '2026-11-29'
const basePath = `data/v1/r/${revision.releaseId}/`
const hoshiarpur = [75.91, 31.53] as const
const gurdaspur = [75.40, 32.04] as const

// The Tanda Urmur and Kalanaur radish prices come from the plan's example.
// Additional quotes, all costs, routes and GPS polygons are demonstration inputs.
const marketData = [
  { id: 'pb-tanda-urmur', district: 'hoshiarpur', en: 'Tanda Urmur', hi: 'टांडा उरमुड़', sourceName: 'Tanda Urmur APMC', km: 10, reverseKm: 42, bounds: [1000, 1200, 1500], fee: 0 },
  { id: 'pb-kalanaur', district: 'gurdaspur', en: 'Kalanaur', hi: 'कलानौर', sourceName: 'Kalanaur APMC', km: 30, reverseKm: 10, bounds: [1700, 1700, 1700], fee: 0 },
  { id: 'pb-dasuya', district: 'hoshiarpur', en: 'Dasuya', hi: 'दसूया', km: 18, reverseKm: 34, bounds: [1350, 1510, 1600], fee: 1 },
  { id: 'pb-mukerian', district: 'hoshiarpur', en: 'Mukerian', hi: 'मुकेरियां', km: 26, reverseKm: 28, bounds: [1400, 1550, 1660], fee: 2 },
  { id: 'pb-dinanagar', district: 'gurdaspur', en: 'Dinanagar', hi: 'दीनानगर', km: 43, reverseKm: 16, bounds: [1170, 1260, 1380], fee: 0 },
  { id: 'pb-garhdiwala', district: 'hoshiarpur', en: 'Garhdiwala', hi: 'गढ़दीवाला', km: 14, reverseKm: 46, bounds: [970, 1130, 1210], fee: 0 },
] as const

const markets: Market[] = marketData.map(({ id, district, en, hi, fee, ...source }) => ({
  id, sourceTuple: ['Punjab', district === 'hoshiarpur' ? 'Hoshiarpur' : 'Gurdaspur', 'sourceName' in source ? source.sourceName : en],
  displayDistrictId: district, names: { en, hi }, cropIds: ['radish', 'carrot'],
  channel: 'wholesale', gate: null, verifiedOn: null,
  feePct: fee, feeSource: 'illustrative', feeAsOf: arrivalDate,
}))

const radishQuotes: Quote[] = marketData.map(({ id, bounds: [min, modal, max] }) => ({
  marketId: id, variety: 'Raddish', grade: 'Grade A', min, modal, max, flags: [],
}))

function polygon(districtId: string, west: number, south: number, east: number, north: number) {
  const exterior: Coordinates[] = [[west, south], [east, south], [east, north], [west, north], [west, south]]
  return {
    type: 'Feature', properties: { districtId },
    geometry: { type: 'Polygon', coordinates: [exterior] },
  } as const
}

export const release: FixtureRelease = {
  manifest: {
    ...revision, arrivalDate, fetchedAt: '2026-11-29T12:10:00Z', sourceUpdatedAt: null,
    configRevision: 'illustrative-1', cataloguePath: `${basePath}catalogue.json`, basePath,
  },
  catalogue: {
    ...revision, boundaryPath: `${basePath}boundaries.json`, rulesPath: `${basePath}rules.json`,
    states: [{ id: 'pb', sourceLabel: 'Punjab', names: { en: 'Punjab', hi: 'पंजाब' } }],
    crops: [
      { id: 'radish', sourceLabel: 'Raddish', names: { en: 'Radish', hi: 'मूली' }, stateIds: ['pb'] },
      { id: 'carrot', sourceLabel: 'Carrot', names: { en: 'Carrot', hi: 'गाजर' }, stateIds: ['pb'] },
      { id: 'wheat', sourceLabel: 'Wheat', names: { en: 'Wheat', hi: 'गेहूँ' }, stateIds: ['pb'] },
    ],
    districts: [
      { id: 'hoshiarpur', stateId: 'pb', names: { en: 'Hoshiarpur', hi: 'होशियारपुर' }, anchor: hoshiarpur, neighbourIds: ['gurdaspur'] },
      { id: 'gurdaspur', stateId: 'pb', names: { en: 'Gurdaspur', hi: 'गुरदासपुर' }, anchor: gurdaspur, neighbourIds: ['hoshiarpur'] },
    ],
    vehicles: [
      { id: 'tractor', names: { en: 'Tractor trolley', hi: 'ट्रैक्टर ट्रॉली' }, ratePerVehicleKm: 20, source: 'illustrative', asOf: arrivalDate },
      { id: 'pickup', names: { en: 'Pickup', hi: 'पिकअप' }, ratePerVehicleKm: 28, source: 'illustrative', asOf: arrivalDate },
      { id: 'truck', names: { en: 'Truck', hi: 'ट्रक' }, ratePerVehicleKm: 45, source: 'illustrative', asOf: arrivalDate },
    ],
  },
  boundaries: {
    ...revision, type: 'FeatureCollection',
    features: [polygon('hoshiarpur', 75.70, 31.33, 76.12, 31.73), polygon('gurdaspur', 75.19, 31.84, 75.61, 32.24)],
  },
  rules: { ...revision, validatedRoutes: [], directionEnabled: false, deadbandPct: 3, minDaysPerWeek: 4 },
  markets: { pb: { ...revision, markets } },
  routes: {
    hoshiarpur: {
      ...revision, districtId: 'hoshiarpur', anchor: hoshiarpur,
      routes: marketData.map(({ id, km }) => ({ marketId: id, oneWayKm: km, method: 'estimated', asOf: arrivalDate })),
    },
    gurdaspur: {
      ...revision, districtId: 'gurdaspur', anchor: gurdaspur,
      routes: marketData.map(({ id, reverseKm }) => ({ marketId: id, oneWayKm: reverseKm, method: 'estimated', asOf: arrivalDate })),
    },
  },
  quotes: [
    { ...revision, stateId: 'pb', cropId: 'radish', arrivalDate, quotes: radishQuotes },
    {
      ...revision, stateId: 'pb', cropId: 'carrot', arrivalDate,
      quotes: [
        { marketId: 'pb-dasuya', variety: 'Carrot', grade: 'Grade A', min: 1050, modal: 1250, max: 1400, flags: [] },
        { marketId: 'pb-mukerian', variety: 'Carrot', grade: 'Grade A', min: 1200, modal: 1350, max: 1450, flags: [] },
        { marketId: 'pb-tanda-urmur', variety: 'Carrot', grade: 'Grade B', min: 900, modal: 1000, max: 1100, flags: [] },
      ],
    },
    { ...revision, stateId: 'pb', cropId: 'wheat', arrivalDate, quotes: [] },
  ],
}
