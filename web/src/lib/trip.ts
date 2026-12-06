import Big from 'big.js'

export const DEFAULT_LOAD_QUINTALS = 20
export const DEFAULT_MINIMUM_GAIN_PER_TRIP = 1_000

// Division is used only for numeric output. Keep enough decimal places for subnormal numbers.
const TripDecimal = Big()
TripDecimal.DP = 340

export interface TripInputs {
  loadQuintals: number
  ratePerVehicleKm: number | null
  minimumGainPerTrip: number
}

export interface TripCandidate {
  mandiId: string
  oneWayKm: number | null
  feePct: number | null
  modalPerQuintal: number | null
}

export interface TripEstimate {
  mandiId: string
  oneWayKm: number
  freightPerTrip: number
  freightPerQuintal: number
  feePerQuintal: number
  netPerQuintal: number
  netPerTrip: number
  gainPerQuintal: number | null
  gainPerTrip: number | null
}

export interface Comparison {
  baselineId: string | null
  baselineStatus: 'ready' | 'unknown-distance' | 'missing-quote' | 'missing-costs' | 'no-candidates'
  ranked: TripEstimate[]
  best: (TripEstimate & { gainPerQuintal: number; gainPerTrip: number }) | null
  exceedsMinimumGain: boolean
  leadingExceedsMinimumGain: boolean
}

export function isInRange(value: number | null, min: number, max = Infinity): value is number {
  return value !== null && Number.isFinite(value) && value >= min && value <= max
}

function compareId(first: string, second: string) {
  return first < second ? -1 : first > second ? 1 : 0
}

/** Share the ranking's full cost and numeric eligibility with the default lot picker. */
export function tripEstimator({ loadQuintals, ratePerVehicleKm }: TripInputs) {
  const roundTripRate = isInRange(loadQuintals, 0) && loadQuintals > 0 && isInRange(ratePerVehicleKm, 0)
    ? new TripDecimal(ratePerVehicleKm).times(2) : null
  return ({ mandiId, oneWayKm, feePct, modalPerQuintal }: TripCandidate) => {
    if (!roundTripRate || !isInRange(oneWayKm, 0) ||
      !isInRange(feePct, 0, 100) || !isInRange(modalPerQuintal, 100)) return null
    const freight = roundTripRate.times(oneWayKm)
    const modal = new TripDecimal(modalPerQuintal)
    const fee = modal.times(feePct).times('0.01')
    // With one positive load for the lot, ordering by net per trip also orders net per quintal.
    const exactNetPerTrip = modal.minus(fee).times(loadQuintals).minus(freight)
    const freightPerTrip = Number(freight)
    const freightPerQuintal = Number(freight.div(loadQuintals))
    const feePerQuintal = Number(fee)
    const netPerQuintal = Number(exactNetPerTrip.div(loadQuintals))
    const netPerTrip = Number(exactNetPerTrip)
    if (![freightPerTrip, freightPerQuintal, feePerQuintal, netPerQuintal, netPerTrip].every(Number.isFinite)) return null
    const estimate: TripEstimate = {
      mandiId, oneWayKm, freightPerTrip, freightPerQuintal, feePerQuintal,
      netPerQuintal, netPerTrip, gainPerQuintal: null, gainPerTrip: null,
    }
    return { estimate, exactNetPerTrip }
  }
}

export function compareTrips(
  candidates: readonly TripCandidate[],
  inputs: TripInputs,
  context: { fresh: boolean; lotConfirmed: boolean },
): Comparison {
  const knownDistances = candidates.flatMap((candidate) =>
    isInRange(candidate.oneWayKm, 0) ? [{ ...candidate, oneWayKm: candidate.oneWayKm }] : [],
  )
  const baseline = knownDistances.length === candidates.length
    ? knownDistances.sort((a, b) => a.oneWayKm - b.oneWayKm || compareId(a.mandiId, b.mandiId))[0]
    : undefined
  const { minimumGainPerTrip } = inputs
  const estimateTrip = tripEstimator(inputs)
  const estimates = knownDistances.flatMap((candidate) => {
    const estimate = estimateTrip(candidate)
    return estimate ? [estimate] : []
  })

  const baselineNet = estimates.find(({ estimate }) => estimate.mandiId === baseline?.mandiId)?.exactNetPerTrip
  const ordered = estimates.sort((a, b) =>
    b.exactNetPerTrip.cmp(a.exactNetPerTrip) || a.estimate.oneWayKm - b.estimate.oneWayKm
    || compareId(a.estimate.mandiId, b.estimate.mandiId),
  )
  const ranked = ordered.map(({ estimate, exactNetPerTrip }) => {
    if (baselineNet) {
      const gain = exactNetPerTrip.minus(baselineNet)
      const gainPerTrip = Number(gain)
      const gainPerQuintal = Number(gain.div(inputs.loadQuintals))
      if (Number.isFinite(gainPerTrip) && Number.isFinite(gainPerQuintal)) {
        return { ...estimate, gainPerTrip, gainPerQuintal }
      }
    }
    return estimate
  })

  const candidate = ranked[0]
  const best = context.fresh && context.lotConfirmed && ranked.length >= 2
    && candidate?.gainPerTrip != null && candidate.gainPerQuintal != null
    ? { ...candidate, gainPerTrip: candidate.gainPerTrip, gainPerQuintal: candidate.gainPerQuintal }
    : null
  const leadingGain = baselineNet ? ordered[0]?.exactNetPerTrip.minus(baselineNet) : undefined
  const leadingExceedsMinimumGain = leadingGain !== undefined && isInRange(minimumGainPerTrip, 0)
    && leadingGain.gt(minimumGainPerTrip)
  return {
    baselineId: baseline?.mandiId ?? null,
    baselineStatus: baselineNet ? 'ready'
      : baseline ? (baseline.modalPerQuintal === null ? 'missing-quote' : 'missing-costs')
      : candidates.length ? 'unknown-distance' : 'no-candidates',
    ranked,
    best,
    exceedsMinimumGain: best !== null && leadingExceedsMinimumGain,
    leadingExceedsMinimumGain,
  }
}
