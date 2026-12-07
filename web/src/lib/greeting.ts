import type { Language } from './contracts'

const clock = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', hourCycle: 'h23', timeZone: 'Asia/Kolkata' })
const greetings = [
  ['Hello, welcome', 'नमस्ते, आपका स्वागत है'],
  ['Good morning', 'राम राम, सुप्रभात'],
  ['Good afternoon', 'नमस्कार, शुभ दोपहर'],
  ['Good evening', 'राम राम, शुभ संध्या'],
] as const

export function greeting(now: number, language: Language) {
  const hour = Number(clock.format(now))
  const period = hour < 4 || hour >= 21 ? 0 : hour < 12 ? 1 : hour < 17 ? 2 : 3
  return greetings[period][language === 'hi' ? 1 : 0]
}
