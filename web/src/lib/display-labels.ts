import { fill } from '../i18n/fill'
import type { Catalogue, Language, Lot } from './contracts'

export function lotDisplayParts(crop: Catalogue['crops'][number], lot: Lot, language: Language, gradeA: string) {
  const variety = lot.variety.trim()
  const repeatsCrop = [crop.sourceLabel, ...Object.values(crop.names)]
    .some((name) => name.toLowerCase() === variety.toLowerCase())
  // Some soybean lots repeat a misspelling of the crop before a qualifier.
  const qualifier = repeatsCrop ? '' : crop.id === 'soybean'
    ? variety.replace(/^soyabeen(?:\s*·\s*|$)/i, '') : variety
  const grade = lot.grade.trim()
  return [crop.names[language], qualifier, grade.toLowerCase() === 'grade a' ? gradeA : grade] as const
}

export function districtCentreLabel(name: string, template: string) {
  const district = name.trim().replace(/(?:\s+(?:district|ज़िला|ज़िला|जिला))+$/iu, '')
  return fill(template, { district })
}
