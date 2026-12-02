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

it('resolves the previous Hindi market name to the market with the new display name', () => {
  const markets = release.markets.pb!.markets.map((market) => market.id === 'pb-tanda-urmur'
    ? { ...market, names: { ...market.names, hi: 'उड़मुड़ टांडा' }, searchAliases: ['टांडा उड़मुड़'] } : market)
  for (const name of ['टांडा उड़मुड़', 'उड़मुड़ टांडा']) {
    expect(matchTranscript(`मूली ${name} में`, release.catalogue.crops, markets)).toMatchObject({
      crop: { id: 'radish' }, market: { id: 'pb-tanda-urmur', names: { hi: 'उड़मुड़ टांडा' } },
    })
  }
})
