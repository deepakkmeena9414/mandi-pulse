import { useState } from 'react'
import type { Language } from '../lib/contracts'
import { useRegionManifest } from '../lib/region-manifest'

const base = import.meta.env.BASE_URL

/** Mount inside an after-paint slot. Only the selected asset can be requested. */
export default function RegionArt({ stateId, language, kind = 'line' }: {
  stateId: string
  language: Language
  kind?: 'line' | 'photo'
}) {
  const data = useRegionManifest()
  const [failedPhoto, setFailedPhoto] = useState('')
  const [loadedPhoto, setLoadedPhoto] = useState('')
  const [failedArt, setFailedArt] = useState('')
  const [loadedArt, setLoadedArt] = useState('')
  const asset = data?.[stateId]
  if (!asset) return null

  if (kind === 'photo' && asset.photo && failedPhoto !== asset.photo) {
    const { photo, width, height, place, credit, attribution, licence, source } = asset
    const hi = language === 'hi'
    const loaded = loadedPhoto === photo
    return <figure className="regional-photo">
      <div className="regional-photo-frame">
        <img key={photo} src={base + photo} alt="" width={width} height={height} loading="lazy" decoding="async"
          data-loaded={loaded} onLoad={() => setLoadedPhoto(photo)} onError={() => setFailedPhoto(photo)} />
      </div>
      {loaded && <figcaption className="meta">
        <span className="photo-place">{place[language]}</span>
        {hi ? 'फ़ोटो: ' : 'Photo: '}
        <a href={source} target="_blank" rel="noreferrer">{credit}{attribution && attribution !== credit ? ` (${attribution})` : ''}</a>
        {' · '}<a href={licence.url} target="_blank" rel="noreferrer">{licence.name}</a>
        {' · '}{hi ? 'आकार बदला गया' : 'resized'}
      </figcaption>}
    </figure>
  }
  return failedArt === asset.art ? null : <img className="regional-line" src={base + asset.art}
    alt="" aria-hidden="true" decoding="async" data-loaded={loadedArt === asset.art}
    onLoad={() => setLoadedArt(asset.art)} onError={() => setFailedArt(asset.art)} />
}

export function ImageCredits({ language }: { language: Language }) {
  const manifest = useRegionManifest()
  const hi = language === 'hi'
  if (!manifest) return null
  return <ul role="list">
    {Object.entries(manifest).map(([id, asset]) => asset.photo && <li key={id}>
      <strong>{asset.title}</strong>
      <p>{asset.credit}{asset.attribution && asset.attribution !== asset.credit ? ` (${asset.attribution})` : ''}</p>
      <a className="about-link" href={asset.licence.url} target="_blank" rel="noreferrer">{asset.licence.name}</a>
      {' · '}<a className="about-link" href={asset.source} target="_blank" rel="noreferrer">{hi ? 'कॉमन्स स्रोत' : 'Commons source'}</a>
    </li>)}
  </ul>
}
