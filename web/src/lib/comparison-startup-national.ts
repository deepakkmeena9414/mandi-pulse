import { loadAboutPointer, loadEntry, loadSelection, openPicker, recheckHealth, V2LoadError } from './v2-comparison'

// Exposing the module namespace here would pin detail and compatibility helpers to startup.
const comparison = { loadAboutPointer, loadEntry, loadSelection, openPicker, recheckHealth, V2LoadError }
export type ComparisonReader = typeof comparison

export function loadV2Comparison() {
  return Promise.resolve(comparison)
}
