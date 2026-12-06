import type { District, ReleaseBundle, Lot, QuoteShard, V2District } from './contracts'

const istDate = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit',
})

export function todayInIst(date = new Date()) {
  const parts = istDate.formatToParts(date)
  return ['year', 'month', 'day'].map((field) => parts.find(({ type }) => type === field)?.value).join('-')
}

export function sameLot(first: Lot, second: Lot) {
  return first.variety === second.variety && first.grade === second.grade
}

export function lotKey(lot: Lot) {
  return JSON.stringify([lot.variety, lot.grade])
}

export function allQuotes(shard: QuoteShard | undefined) {
  return [...(shard?.quotes ?? []), ...(shard?.carriedQuotes ?? [])]
}

export function districtMarkets(release: ReleaseBundle, district: District, cropId: string) {
  const localIds = new Set([district.id, ...district.neighbourIds.filter((id) =>
    release.catalogue.districts.some((item) => item.id === id && item.stateId === district.stateId),
  )])
  return (release.markets[district.stateId]?.markets ?? []).filter((market) =>
    market.channel === 'wholesale' && market.displayDistrictId !== null && localIds.has(market.displayDistrictId) && market.cropIds.includes(cropId),
  )
}

export function lotOptions(quotes: readonly Lot[]) {
  const groups = new Map<string, { lot: Lot; count: number }>()
  for (const { variety, grade } of quotes) {
    const lot = { variety, grade }
    const key = lotKey(lot)
    groups.set(key, { lot, count: (groups.get(key)?.count ?? 0) + 1 })
  }
  return [...groups.values()].sort((a, b) => {
    const first = lotKey(a.lot)
    const second = lotKey(b.lot)
    return b.count - a.count || (first < second ? -1 : first > second ? 1 : 0)
  }).map(({ lot }) => lot)
}

export function v2DistrictMarkets(district: V2District, cropId: string) {
  return district.markets.filter(({ cropIds }) => cropIds.includes(cropId))
}
