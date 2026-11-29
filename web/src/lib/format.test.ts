import { describe, expect, it } from 'vitest'
import { formatters } from './format'

describe('display currency', () => {
  it.each(['en', 'hi'] as const)('uses Indian grouping and precision appropriate to the unit in %s', (language) => {
    const { rupees } = formatters(language)
    expect(rupees(1640)).toBe('₹1,640')
    expect(rupees(123456.78, 2, true)).toBe('+₹1,23,456.78')
    expect(rupees(-100.1)).toBe('-₹100.1')
    expect(rupees(99.125)).toBe('₹99.13')
    expect(rupees(99.51, 0)).toBe('₹100')
    expect(rupees(0, 0, true)).toBe('₹0')
  })
})
