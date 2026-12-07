import { describe, expect, it } from 'vitest'
import { greeting } from './greeting'

describe('the greeting follows the current hour in India', () => {
  it.each([
    ['03:59', 'Hello, welcome', 'नमस्ते, आपका स्वागत है'],
    ['04:00', 'Good morning', 'राम राम, सुप्रभात'],
    ['11:59', 'Good morning', 'राम राम, सुप्रभात'],
    ['12:00', 'Good afternoon', 'नमस्कार, शुभ दोपहर'],
    ['17:00', 'Good evening', 'राम राम, शुभ संध्या'],
    ['21:00', 'Hello, welcome', 'नमस्ते, आपका स्वागत है'],
  ])('greets in both languages at %s IST', (time, english, hindi) => {
    const now = Date.parse(`2026-12-08T${time}:00+05:30`)
    expect(greeting(now, 'en')).toBe(english)
    expect(greeting(now, 'hi')).toBe(hindi)
  })
})
