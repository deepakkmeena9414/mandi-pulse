import { fill } from '../i18n/fill'
import type { Catalogue, Language, Lot } from './contracts'

export function lotDisplayParts(crop: Catalogue['crops'][number], lot: Lot, language: Language, gradeA: string) {
  const parts = [crop.names[language]]
  const seen = new Set([crop.sourceLabel, ...Object.values(crop.names)].map((label) => label.trim().toLowerCase()))
  // The soybean variety uses a different source spelling from the commodity.
  if (crop.id === 'soybean') seen.add('soyabeen')
  for (const label of [lot.variety, lot.grade].flatMap((value) => value.split('·'))) {
    const key = label.trim().toLowerCase()
    if (!key || seen.has(key)) continue
    parts.push(key === 'grade a' ? gradeA : label.trim())
    seen.add(key)
  }
  return parts
}

export function districtCentreLabel(name: string, template: string) {
  const district = name.trim().replace(/(?:\s+(?:district|ज़िला|ज़िला|जिला))+$/iu, '')
  return fill(template, { district })
}
