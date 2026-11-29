import { describe, expect, it } from 'vitest'
import { compareTrips, DEFAULT_LOAD_QUINTALS, DEFAULT_MINIMUM_GAIN_PER_TRIP } from './trip'
import type { TripCandidate, TripInputs } from './trip'

const freshConfirmed = { fresh: true, lotConfirmed: true }
const defaults: TripInputs = {
  loadQuintals: DEFAULT_LOAD_QUINTALS,
  ratePerVehicleKm: 20,
  minimumGainPerTrip: DEFAULT_MINIMUM_GAIN_PER_TRIP,
}
const tanda: TripCandidate = { mandiId: 'pb-tanda-urmur', oneWayKm: 10, modalPerQuintal: 1200, feePct: 0 }
const kalanaur: TripCandidate = { mandiId: 'pb-kalanaur', oneWayKm: 30, modalPerQuintal: 1700, feePct: 0 }

function run(candidates: TripCandidate[], inputs: Partial<TripInputs> = {}) {
  return compareTrips(candidates, { ...defaults, ...inputs }, freshConfirmed)
}

describe('trip comparison', () => {
  it('reproduces the worked radish example with unequal routes and round-trip freight', () => {
    const result = run([kalanaur, tanda], { loadQuintals: 10 })
    expect(result.baselineId).toBe(tanda.mandiId)
    expect(result.ranked[1]).toMatchObject({ netPerQuintal: 1160, freightPerTrip: 400, gainPerTrip: 0 })
    expect(result.best).toMatchObject({
      mandiId: kalanaur.mandiId, netPerQuintal: 1580, netPerTrip: 15800,
      freightPerTrip: 1200, freightPerQuintal: 120, gainPerQuintal: 420, gainPerTrip: 4200,
    })
    expect(result.exceedsMinimumGain).toBe(true)
  })

  it('uses 20 quintals and a ₹1,000 strict threshold by default', () => {
    expect(DEFAULT_LOAD_QUINTALS).toBe(20)
    expect(DEFAULT_MINIMUM_GAIN_PER_TRIP).toBe(1000)
    const exactly = { ...kalanaur, modalPerQuintal: 1290 }
    expect(run([exactly, tanda]).best?.gainPerTrip).toBe(1000)
    expect(run([exactly, tanda]).exceedsMinimumGain).toBe(false)
    expect(run([{ ...exactly, modalPerQuintal: 1290.01 }, tanda]).exceedsMinimumGain).toBe(true)
  })

  it('uses the shorter route when both radish markets net exactly ₹950/q', () => {
    const result = run([kalanaur, tanda], { loadQuintals: 1.312, ratePerVehicleKm: 16.4 })
    expect(result.ranked.map(({ mandiId, netPerQuintal, gainPerTrip }) =>
      [mandiId, netPerQuintal, gainPerTrip],
    )).toEqual([[tanda.mandiId, 950, 0], [kalanaur.mandiId, 950, 0]])
    expect(result.best?.mandiId).toBe(tanda.mandiId)
  })

  it('applies percentage points to gross modal on a fractional load', () => {
    const result = run([{ ...tanda, modalPerQuintal: 1234.56, feePct: 2.5 }], { loadQuintals: 12.5 })
    expect(result.ranked[0]?.feePerQuintal).toBeCloseTo(30.864)
    expect(result.ranked[0]?.freightPerQuintal).toBe(32)
    expect(result.ranked[0]?.netPerTrip).toBeCloseTo(14646.2)
    expect(result.best).toBeNull()
  })

  it.each([0, -1, NaN, Infinity, -Infinity])('rejects invalid load %s', (loadQuintals) => {
    const result = run([tanda, kalanaur], { loadQuintals })
    expect(result.ranked).toEqual([])
    expect(result.baselineStatus).toBe('missing-costs')
  })

  it.each([null, -1, NaN, Infinity])('rejects invalid freight rate %s without changing the baseline', (ratePerVehicleKm) => {
    const result = run([tanda, kalanaur], { ratePerVehicleKm })
    expect(result.ranked).toEqual([])
    expect(result.baselineId).toBe(tanda.mandiId)
  })

  it.each([null, -1, NaN, 100.1])('rejects invalid fee %s and preserves known estimates', (feePct) => {
    const result = run([{ ...tanda, feePct }, kalanaur])
    expect(result.baselineStatus).toBe('missing-costs')
    expect(result.ranked).toHaveLength(1)
    expect(result.ranked[0]?.gainPerTrip).toBeNull()
  })

  it('allows confirmed zeros and a 100% fee', () => {
    const result = run([{ ...tanda, oneWayKm: 0, feePct: 100 }], { ratePerVehicleKm: 0 })
    expect(result.ranked[0]).toMatchObject({ freightPerTrip: 0, netPerQuintal: 0, gainPerTrip: 0 })
  })

  it('sorts ties by distance and then stable ID, also breaking baseline ties by ID', () => {
    const candidate = { ...tanda, mandiId: 'z' }
    const result = run([candidate, { ...kalanaur, modalPerQuintal: 1240 }, { ...candidate, mandiId: 'a' }])
    expect(result.ranked.map(({ mandiId }) => mandiId)).toEqual(['a', 'z', kalanaur.mandiId])
    expect(result.baselineId).toBe('a')
    expect(result.ranked.map(({ gainPerTrip }) => gainPerTrip)).toEqual([0, 0, 0])
  })

  it('orders by unrounded amounts and retains losses', () => {
    const result = run([tanda, { ...kalanaur, modalPerQuintal: 1240.001 }, { ...kalanaur, mandiId: 'loss', modalPerQuintal: 1230 }])
    expect(result.best?.mandiId).toBe(kalanaur.mandiId)
    expect(result.ranked.at(-1)).toMatchObject({ gainPerQuintal: -10, gainPerTrip: -200 })
  })

  it('keeps the nearest covered mandi even when it has no matching quote', () => {
    const result = run([{ ...tanda, modalPerQuintal: null }, kalanaur, { ...kalanaur, mandiId: 'other' }])
    expect(result.baselineId).toBe(tanda.mandiId)
    expect(result.baselineStatus).toBe('missing-quote')
    expect(result.ranked.map(({ gainPerTrip }) => gainPerTrip)).toEqual([null, null])
    expect(result.best).toBeNull()
  })

  it('cannot establish the nearest when any covered distance is unresolved', () => {
    const result = run([tanda, kalanaur, { ...tanda, mandiId: 'unknown', oneWayKm: null, modalPerQuintal: null }])
    expect(result.baselineStatus).toBe('unknown-distance')
    expect(result.baselineId).toBeNull()
    expect(result.ranked).toHaveLength(2)
    expect(result.best).toBeNull()
  })

  it('uses effective distance consistently for rankings and baseline', () => {
    const result = run([tanda, { ...kalanaur, oneWayKm: 1 }])
    expect(result.baselineId).toBe(kalanaur.mandiId)
    expect(result.best?.gainPerTrip).toBe(0)
    expect(result.ranked[1]?.gainPerTrip).toBe(-10360)
  })

  it.each([
    { fresh: false, lotConfirmed: true },
    { fresh: true, lotConfirmed: false },
  ])('keeps estimates available without an eligible hero under %j', (context) => {
    const result = compareTrips([tanda, kalanaur], defaults, context)
    expect(result.ranked).toHaveLength(2)
    expect(result.best).toBeNull()
    expect(result.exceedsMinimumGain).toBe(false)
  })
})
