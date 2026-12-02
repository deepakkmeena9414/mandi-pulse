import { expect, it } from 'vitest'
import { en } from '../i18n/en'
import { hi } from '../i18n/hi'
import { districtCentreLabel, lotDisplayParts } from './display-labels'

const soybean = { id: 'soybean', names: { hi: 'सोयाबीन', en: 'Soybean' }, sourceLabel: 'Soyabean', stateIds: ['mp'] }

it.each([
  ['en', en, 'Soybean', 'Indore District', 'Indore district centre'],
  ['hi', hi, 'सोयाबीन', 'इन्दौर ज़िला', 'इन्दौर ज़िला केंद्र'],
] as const)('labels the soybean lot and district centres in %s', (language, t, crop, district, centre) => {
  expect(lotDisplayParts(soybean, { variety: ' Soyabeen ', grade: 'FAQ' }, language, t.gradeA)).toEqual([crop, '', 'FAQ'])
  expect(lotDisplayParts(soybean, { variety: 'Soyabeen ·Non-FAQ', grade: 'Non-FAQ' }, language, t.gradeA)).toEqual([crop, 'Non-FAQ', 'Non-FAQ'])
  expect(lotDisplayParts(soybean, { variety: 'Soyabean', grade: 'FAQ' }, language, t.gradeA)).toEqual([crop, '', 'FAQ'])
  expect(lotDisplayParts(soybean, { variety: 'Yellow', grade: 'FAQ' }, language, t.gradeA)).toEqual([crop, 'Yellow', 'FAQ'])
  expect(lotDisplayParts(soybean, { variety: 'Yellow ·FAQ', grade: 'FAQ' }, language, t.gradeA)).toEqual([crop, 'Yellow ·FAQ', 'FAQ'])
  expect(lotDisplayParts(soybean, { variety: 'FAQ', grade: 'FAQ' }, language, t.gradeA)).toEqual([crop, 'FAQ', 'FAQ'])
  expect(districtCentreLabel(district, t.districtCentre)).toBe(centre)
})
