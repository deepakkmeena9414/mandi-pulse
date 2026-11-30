// Explicit what-if inputs for the documented Punjab radish comparison.
// Keep these separate from the publisher's serving registry and validation rules.
export const legacyDefaultSelection = { districtId: 'pb-hoshiarpur', cropId: 'radish' }

export const pilotExample = {
  ...legacyDefaultSelection,
  lot: { variety: 'Raddish', grade: 'Grade A' },
  vehicleId: 'tractor-trolley',
  ratePerVehicleKm: 20,
  routes: { 'pb-tanda-urmur': 10, 'pb-kalanaur': 30 },
  feePct: 0,
}
