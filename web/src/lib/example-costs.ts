// Example freight in rupees per vehicle-kilometre, applied on both legs.
const rates: Readonly<Record<string, number>> = {
  'tractor-trolley': 20,
  tractor: 20, // Legacy catalogue ID for the tractor-trolley.
  pickup: 28,
  truck: 45,
}

export function exampleFreightRate(vehicleId: string): number | null {
  return Object.hasOwn(rates, vehicleId) ? rates[vehicleId]! : null
}

// A shared zero percent leaves the difference in gross proceeds unchanged.
export const exampleFeePct = 0

export const legacyDefaultSelection = { districtId: 'pb-hoshiarpur', cropId: 'radish' }

// The legacy Punjab what-if comparison also has example distances.
export const pilotExample = {
  ...legacyDefaultSelection,
  fixtureReleaseId: 'fixture-2026-11-29',
  lot: { variety: 'Raddish', grade: 'Grade A' },
  vehicleId: 'tractor-trolley',
  routes: { 'pb-tanda-urmur': 10, 'pb-kalanaur': 30 },
}
