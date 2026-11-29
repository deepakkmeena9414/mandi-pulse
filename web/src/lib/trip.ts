export const DEFAULT_LOAD_QUINTALS = 20
export const DEFAULT_MINIMUM_GAIN_PER_TRIP = 1_000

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
}

export function isInRange(value: number | null, min: number, max = Infinity): value is number {
  return value !== null && Number.isFinite(value) && value >= min && value <= max
}

function compareId(first: string, second: string) {
  return first < second ? -1 : first > second ? 1 : 0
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
  const { loadQuintals, ratePerVehicleKm, minimumGainPerTrip } = inputs
  const estimates: TripEstimate[] = []

  if (isInRange(loadQuintals, 0) && loadQuintals > 0 && isInRange(ratePerVehicleKm, 0)) {
    for (const candidate of knownDistances) {
      const { mandiId, oneWayKm, feePct, modalPerQuintal } = candidate
      if (!isInRange(feePct, 0, 100) || !isInRange(modalPerQuintal, 100)) continue

      const freightPerTrip = 2 * oneWayKm * ratePerVehicleKm
      const freightPerQuintal = freightPerTrip / loadQuintals
      const feePerQuintal = modalPerQuintal * feePct / 100
      const netPerQuintal = modalPerQuintal - freightPerQuintal - feePerQuintal
      const netPerTrip = netPerQuintal * loadQuintals
      if (![freightPerTrip, freightPerQuintal, feePerQuintal, netPerQuintal, netPerTrip].every(Number.isFinite)) continue

      estimates.push({
        mandiId, oneWayKm, freightPerTrip, freightPerQuintal, feePerQuintal,
        netPerQuintal, netPerTrip, gainPerQuintal: null, gainPerTrip: null,
      })
    }
  }

  const baselineEstimate = estimates.find(({ mandiId }) => mandiId === baseline?.mandiId)
  const ranked = estimates.sort((a, b) =>
    b.netPerQuintal - a.netPerQuintal || a.oneWayKm - b.oneWayKm || compareId(a.mandiId, b.mandiId),
  )
  if (baselineEstimate) {
    for (const estimate of ranked) {
      const gainPerQuintal = estimate.netPerQuintal - baselineEstimate.netPerQuintal
      const gainPerTrip = gainPerQuintal * loadQuintals
      if (Number.isFinite(gainPerTrip)) {
        estimate.gainPerQuintal = gainPerQuintal
        estimate.gainPerTrip = gainPerTrip
      }
    }
  }

  const candidate = ranked[0]
  const best = context.fresh && context.lotConfirmed && ranked.length >= 2
    && candidate?.gainPerTrip != null && candidate.gainPerQuintal != null
    ? { ...candidate, gainPerTrip: candidate.gainPerTrip, gainPerQuintal: candidate.gainPerQuintal }
    : null
  return {
    baselineId: baseline?.mandiId ?? null,
    baselineStatus: baselineEstimate ? 'ready'
      : baseline ? (baseline.modalPerQuintal === null ? 'missing-quote' : 'missing-costs')
      : candidates.length ? 'unknown-distance' : 'no-candidates',
    ranked,
    best,
    exceedsMinimumGain: best?.gainPerTrip != null && isInRange(minimumGainPerTrip, 0)
      && best.gainPerTrip > minimumGainPerTrip,
  }
}
