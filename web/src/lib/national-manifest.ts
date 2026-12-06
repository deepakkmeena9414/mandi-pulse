import type { Manifest } from './contracts'
import type { V2Entry } from './published-v2'

/** Adapt the v2 pointer for the shared provenance view. */
export function asManifest({ pointer }: V2Entry): Manifest {
  return { ...pointer, schemaVersion: 1, sourceUpdatedAt: null }
}

/** The pilot can replace the district without updating a leftover national state. */
export function restoredStateId(districtId: string | null, stateId?: string | null) {
  const prefix = districtId?.split('-')[0]
  return prefix === 'mp' || prefix === 'up' || prefix === 'pb' ? prefix : stateId ?? prefix
}
