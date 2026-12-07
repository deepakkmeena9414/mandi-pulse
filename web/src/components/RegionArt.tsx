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
  const [failedArt, setFailedArt] = useState('')
  const asset = data?.[stateId]
  if (!asset) return null

  if (kind === 'photo' && asset.photo && failedPhoto !== asset.photo) {
    const { photo, width, height, title, credit, attribution, licence, source } = asset
    const hi = language === 'hi'
    return <figure className="regional-photo">
      <img src={base + photo} alt="" width={width} height={height} loading="lazy" decoding="async"
        onError={() => setFailedPhoto(photo)} />
      <figcaption className="meta">
        <span className="photo-title">{title}</span>
        {hi ? 'फ़ोटो: ' : 'Photo: '}
        <a href={source} target="_blank" rel="noreferrer">{credit}{attribution && attribution !== credit ? ` (${attribution})` : ''}</a>
        {' · '}<a href={licence.url} target="_blank" rel="noreferrer">{licence.name}</a>
        {' · '}{hi ? 'आकार बदला गया' : 'resized'}
      </figcaption>
    </figure>
  }
  return failedArt === asset.art ? null : <img className="regional-line" src={base + asset.art}
    alt="" aria-hidden="true" decoding="async" onError={() => setFailedArt(asset.art)} />
}
