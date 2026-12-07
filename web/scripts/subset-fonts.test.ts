import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { expect, it } from 'vitest'

it('includes the Hindi keys still rendered as picker, comparison and sheet headings in the subset input', () => {
  const source = fileURLToPath(new URL('./hindi-heading-copy.mjs', import.meta.url))
  const input = Object.keys(JSON.parse(execFileSync(process.execPath, [source], { encoding: 'utf8' })))
  expect(input).toEqual(expect.arrayContaining([
    'chooseLanguage', 'chooseState', 'chooseDistrict', 'chooseCrop', 'locationConfirm',
    'locationNearby', 'reportedPrices', 'savedHeadline', 'speak',
    'mapTitle', 'alertTitle', 'health', 'about', 'edit', 'noQuotes', 'screenError', 'howCalculated',
  ]))
})
