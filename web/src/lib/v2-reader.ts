/** The entry to the national reader has no dependency on the pilot bundle loader. */
export const validatedV2CacheName = 'mandi-pulse-validated-v2'

export function loadV2Reader() {
  return import('./published-v2')
}

export function loadV2Comparison() {
  return import('./v2-comparison')
}

export function loadV2Details() {
  return import('./v2-details')
}
