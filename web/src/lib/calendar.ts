export function shiftDate(date: string, days: number) {
  return new Date(Date.parse(date) + days * 86_400_000).toISOString().slice(0, 10)
}

export function trailingDates(date: string, count = 30) {
  return Array.from({ length: count }, (_, index) => shiftDate(date, index - count + 1))
}
