import type { Language } from '../lib/contracts'
import { useRegionManifest } from '../lib/region-manifest'

export default function ImageCredits({ language }: { language: Language }) {
  const manifest = useRegionManifest()
  const hi = language === 'hi'
  if (!manifest) return null
  return <ul role="list">
    {Object.entries(manifest).map(([id, asset]) => asset.photo && <li key={id}>
      <strong>{asset.title}</strong>
      <p>{asset.credit}{asset.attribution && asset.attribution !== asset.credit ? ` (${asset.attribution})` : ''}</p>
      <p>{asset.photoSmall ? '1,280 / 640' : asset.width.toLocaleString('en-IN')} {hi ? 'पिक्सेल चौड़ी' : 'px wide'}</p>
      <a className="about-link" href={asset.licence.url} target="_blank" rel="noreferrer">{asset.licence.name}</a>
      {' · '}<a className="about-link" href={asset.source} target="_blank" rel="noreferrer">{hi ? 'कॉमन्स स्रोत' : 'Commons source'}</a>
    </li>)}
  </ul>
}
