import type { Catalogue } from './contracts'
import { legacyDefaultSelection } from './example-costs'

export interface Selection {
  cropId: string | null
  districtId: string | null
}

export function supportedSelection(catalogue: Catalogue, selection: Selection) {
  const crop = catalogue.crops.find(({ id }) => id === selection.cropId)
  const district = catalogue.districts.find(({ id, stateId }) =>
    id === selection.districtId && crop?.stateIds.includes(stateId))
  return crop && district ? { crop, district } : null
}

export function firstOpenSelection(catalogue: Catalogue) {
  const { districtId, cropId } = catalogue.defaults ?? {}
  if (typeof districtId === 'string' && typeof cropId === 'string') {
    const selection = { districtId, cropId }
    if (supportedSelection(catalogue, selection)) return selection
  }
  if (!supportedSelection(catalogue, legacyDefaultSelection)) {
    for (const district of catalogue.districts) {
      const crop = catalogue.crops.find(({ stateIds }) => stateIds.includes(district.stateId))
      if (crop) return { districtId: district.id, cropId: crop.id }
    }
  }
  return legacyDefaultSelection
}
