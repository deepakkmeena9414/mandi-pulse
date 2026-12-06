import type { Language } from './contracts'

export function formatters(language: Language) {
  const locale = language === 'hi' ? 'hi-IN' : 'en-IN'
  function rupees(value: number, digits = 2, showGain = false) {
    return new Intl.NumberFormat(locale, {
      style: 'currency', currency: 'INR', minimumFractionDigits: 0, maximumFractionDigits: digits,
      signDisplay: showGain ? 'exceptZero' : 'auto',
    }).format(value)
  }
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 3 })
  const date = new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata' })
  const shortDate = new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' })
  const weekdayDate = new Intl.DateTimeFormat(locale, { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Asia/Kolkata' })
  const clock = new Intl.DateTimeFormat(locale, {
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Asia/Kolkata',
  })
  const istTime = (value: string) => clock.format(new Date(value))
  return {
    rupees, number: number.format, istTime,
    weekdayDate: (value: string) => weekdayDate.format(new Date(value)),
    shortDate: (value: string) => shortDate.format(new Date(value)),
    date: (value: string) => date.format(new Date(value)),
    shortTimestamp: (value: string) => `${shortDate.format(new Date(value))}, ${istTime(value)}`,
    timestamp: (value: string) => `${date.format(new Date(value))}, ${istTime(value)}`,
  }
}

export type Formatters = ReturnType<typeof formatters>
