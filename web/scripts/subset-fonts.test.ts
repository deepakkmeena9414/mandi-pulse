import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { expect, it } from 'vitest'

it('includes the Hindi keys rendered as picker, comparison and sheet headings in the subset input', () => {
  const source = fileURLToPath(new URL('./hindi-heading-copy.mjs', import.meta.url))
  const input = Object.keys(JSON.parse(execFileSync(process.execPath, [source], { encoding: 'utf8' })))
  expect(input).toEqual(expect.arrayContaining([
    'brand', 'chooseLanguage', 'chooseState', 'chooseDistrict', 'chooseCrop', 'locationConfirm',
    'locationNearby', 'reportedPrices', 'todayHeadline', 'savedHeadline', 'nearestBest',
    'mapTitle', 'alertTitle', 'health', 'about', 'edit', 'noQuotes', 'screenError', 'howCalculated',
  ]))
})
