import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { districtMarkets, loadFixture, lotOptions, resolveDistrict, todayInIst } from './market-data'

describe('bundled v1 data', () => {
  it('uses the Kolkata calendar boundary independently of the local time zone', () => {
    expect(todayInIst(new Date('2026-11-28T18:29:59Z'))).toBe('2026-11-28')
    expect(todayInIst(new Date('2026-11-28T18:30:00Z'))).toBe('2026-11-29')
  })

  it('loads matching release shards with more candidates than displayed ranks', async () => {
    const release = await loadFixture()
    const district = release.catalogue.districts[0]!
    expect(districtMarkets(release, district, 'radish')).toHaveLength(6)
    expect(districtMarkets(release, district, 'wheat')).toHaveLength(0)
  })

  it('traces the two observed radish quotes to exact market tuples in the saved capture', async () => {
    const capture = JSON.parse(readFileSync(
      new URL('../../../data/snapshots/2026-11-29.json', import.meta.url), 'utf8',
    )) as { records: Record<string, string | number>[] }
    const release = await loadFixture()
    const shard = release.quotes.find(({ stateId, cropId }) => stateId === 'pb' && cropId === 'radish')!
    for (const [id, displayName] of [['pb-tanda-urmur', 'Tanda Urmur'], ['pb-kalanaur', 'Kalanaur']]) {
      const market = release.markets.pb!.markets.find((entry) => entry.id === id)!
      const quote = shard.quotes.find(({ marketId }) => marketId === id)!
      const [state, district, name] = market.sourceTuple
      expect(market.names.en).toBe(displayName)
      const matches = capture.records.filter((row) =>
        row.state === state && row.district === district && row.market === name && row.commodity === 'Raddish'
        && row.variety === quote.variety && row.grade === quote.grade && row.arrival_date === '29/11/2026',
      )
      expect(matches).toHaveLength(1)
      expect(matches[0]).toMatchObject({ min_price: quote.min, modal_price: quote.modal, max_price: quote.max })
    }
  })

  it('resolves a point on device and sends boundary edges and uncovered points to manual selection', async () => {
    const { boundaries } = await loadFixture()
    expect(resolveDistrict(boundaries, [75.91, 31.53])).toBe('hoshiarpur')
    expect(resolveDistrict(boundaries, [75.70, 31.53])).toBeNull()
    expect(resolveDistrict(boundaries, [72, 30])).toBeNull()
  })

  it('counts exact lots and breaks ties by their source labels', () => {
    const gradeA = { variety: 'Carrot', grade: 'Grade A' }
    const gradeB = { variety: 'Carrot', grade: 'Grade B' }
    expect(lotOptions([gradeB, gradeA])).toEqual([gradeA, gradeB])
    expect(lotOptions([gradeA, gradeB, gradeB])).toEqual([gradeB, gradeA])
  })
})
