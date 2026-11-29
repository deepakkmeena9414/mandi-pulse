import type { Language } from './contracts'

export function formatters(language: Language) {
  const locale = language === 'hi' ? 'hi-IN' : 'en-IN'
  function rupees(value: number, digits = 2, showGain = false) {
    const fractionDigits = Math.abs(value) >= 100 ? 0 : digits
    return new Intl.NumberFormat(locale, {
      style: 'currency', currency: 'INR', minimumFractionDigits: fractionDigits, maximumFractionDigits: fractionDigits,
      signDisplay: showGain ? 'exceptZero' : 'auto',
    }).format(value)
  }
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 3 })
  const date = new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata' })
  const shortDate = new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' })
  const timestamp = new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })
  return { shortDate: (value: string) => shortDate.format(new Date(value)), rupees, number: number.format, date: (value: string) => date.format(new Date(value)), timestamp: (value: string) => timestamp.format(new Date(value)) }
}

export type Formatters = ReturnType<typeof formatters>
