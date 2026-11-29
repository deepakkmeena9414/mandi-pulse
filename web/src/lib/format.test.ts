import { describe, expect, it } from 'vitest'
import { formatters } from './format'

describe('display currency', () => {
  it.each(['en', 'hi'] as const)('uses Indian grouping and whole rupees at or above ₹100 in %s', (language) => {
    const { rupees } = formatters(language)
    expect(rupees(1640)).toBe('₹1,640')
    expect(rupees(123456.78, 2, true)).toBe('+₹1,23,457')
    expect(rupees(-100.1)).toBe('-₹100')
    expect(rupees(99.125)).toBe('₹99.13')
    expect(rupees(0, 0, true)).toBe('₹0')
  })
})
