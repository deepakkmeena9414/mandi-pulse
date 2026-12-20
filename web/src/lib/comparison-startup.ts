import type { ComparisonReader } from './comparison-startup-national'

export function loadV2Comparison(): Promise<ComparisonReader> {
  return import('./v2-comparison')
}
