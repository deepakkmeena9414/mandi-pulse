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
  const timestamp = new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })
  const shortTime = new Intl.DateTimeFormat(locale, {
    hour: 'numeric', minute: '2-digit', hour12: true, timeZone: 'Asia/Kolkata',
    ...(language === 'hi' ? { dayPeriod: 'long' } : {}),
  })
  function shortTimestamp(value: string) {
    const instant = new Date(value)
    return `${shortDate.format(instant)}, ${shortTime.format(instant)}`
  }
  const istTime = new Intl.DateTimeFormat(locale, {
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Asia/Kolkata',
  })
  return { istTime: (value: string) => istTime.format(new Date(value)), shortTimestamp, weekdayDate: (value: string) => weekdayDate.format(new Date(value)), shortDate: (value: string) => shortDate.format(new Date(value)), rupees, number: number.format, date: (value: string) => date.format(new Date(value)), timestamp: (value: string) => timestamp.format(new Date(value)) }
}

export type Formatters = ReturnType<typeof formatters>
