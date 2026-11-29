import { expect, it } from 'vitest'
import { release } from '../../fixtures/nov-29'
import { matchTranscript } from './voice'

it('matches a configured Indian-language crop and optional market by whole words', () => {
  const crops = release.catalogue.crops
  const markets = release.markets.pb!.markets
  expect(matchTranscript('आज मूली कलानौर में बेचूँ?', crops, markets)).toMatchObject({
    crop: { id: 'radish' }, market: { id: 'pb-kalanaur' },
  })
  expect(matchTranscript('What is the price of RADDISH at Tanda Urmur APMC?', crops, markets)).toMatchObject({
    crop: { id: 'radish' }, market: { id: 'pb-tanda-urmur' },
  })
  expect(matchTranscript('Buckwheat and carrots', crops, markets).crop).toBeUndefined()
  expect(matchTranscript('Wheat or radish', crops, markets).crop).toBeUndefined()
})
