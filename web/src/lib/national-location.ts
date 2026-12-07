import type { V2State } from './contracts'
import type { openPicker } from './v2-comparison'
import { loadAnchors, loadPolygons } from './v2-details'
import { polygonCandidateStates, suggestDistricts } from './resolve-district'
import type { LocationFix } from './resolve-district'

export function findDistrict(picker: Awaited<ReturnType<typeof openPicker>>, fix: () => LocationFix | null, known?: V2State) {
  const entry = picker.entry
  let anchors: ReturnType<typeof loadAnchors> | undefined
  const getAnchors = () => anchors ??= loadAnchors(entry)
  return suggestDistricts(fix, async () => {
    let candidates = entry.catalogue.states.filter(({ hasPolygons }) => hasPolygons).map(({ id }) => id)
    if (candidates.length > 1) {
      const geography = await getAnchors()
      const current = fix()
      if (!current) return []
      candidates = polygonCandidateStates(current, geography, candidates)
    }
    const outcomes = await Promise.allSettled(candidates.map(async (stateId) => {
      const index = known?.releaseId === entry.pointer.releaseId && known.stateId === stateId
        ? known : await picker.loadState(stateId)
      if (!fix() || index.releaseId !== entry.pointer.releaseId) return null
      const polygons = await loadPolygons(entry, index)
      return { features: polygons?.features ?? [],
        districts: index.districts.map(({ id: districtId, names }) => ({ stateId, districtId, names })) }
    }))
    return outcomes.flatMap((result) => result.status === 'fulfilled' && result.value ? [result.value] : [])
  }, getAnchors)
}
