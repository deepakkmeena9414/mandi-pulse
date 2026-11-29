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
