import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { Language } from '../lib/contracts'
import { observePlaceMotion } from '../lib/place-motion'
import { useRegionManifest } from '../lib/region-manifest'
import type { RegionAsset } from '../lib/region-manifest'
import './RegionArt.css'

const base = import.meta.env.BASE_URL

function connection() {
  return (navigator as Navigator & {
    connection?: EventTarget & { saveData?: boolean; effectiveType?: string }
  }).connection
}

function allowPhoto() {
  const network = connection()
  return !network?.saveData && network?.effectiveType !== 'slow-2g' && network?.effectiveType !== '2g'
}

function watchConnection(change: () => void) {
  const network = connection()
  network?.addEventListener('change', change)
  return () => network?.removeEventListener('change', change)
}

function PlaceCredit({ asset, language }: { asset: Extract<RegionAsset, { photo: string }>; language: Language }) {
  const place = asset.place[language]
  const hi = language === 'hi'
  const citation = <>
    <a href={asset.source} target="_blank" rel="noreferrer">{hi ? 'फ़ोटो: ' : 'Photo: '}
      {asset.credit}{asset.attribution && asset.attribution !== asset.credit ? ` (${asset.attribution})` : ''}</a>
    {' · '}<a href={asset.licence.url} target="_blank" rel="noreferrer">{asset.licence.name}</a>
    {' · '}{hi ? 'आकार बदला गया' : 'resized'}
  </>
  return <figcaption className="place-credit">
    <div className="place-credit-wide"><strong>{place}</strong><div>{citation}</div></div>
    <details className="place-credit-phone">
      <summary tabIndex={0} aria-label={`${place} · ${hi ? 'फ़ोटो का श्रेय' : 'Photo credit'}`}>
        <span className="place-credit-name">{place}</span>
        <span aria-hidden="true">©</span>
      </summary>
      <div className="place-credit-panel"><strong>{place}</strong><div>{citation}</div></div>
    </details>
  </figcaption>
}

function Backdrop({ asset, language, photoAllowed }: { asset: RegionAsset; language: Language; photoAllowed: boolean }) {
  const viewport = useRef<HTMLDivElement>(null)
  const [photoState, setPhotoState] = useState<'pending' | 'ready' | 'failed'>('pending')
  const [artLoaded, setArtLoaded] = useState(false)
  const small = photoAllowed && photoState !== 'failed' && asset.photo ? asset.photoSmall : undefined
  const ready = Boolean(small && photoState === 'ready')
  useEffect(() => {
    const node = viewport.current!
    const band = node.closest<HTMLElement>('.place-band')
    return band ? observePlaceMotion(node, band) : undefined
  }, [])

  function reveal(image: HTMLImageElement) {
    const source = image.currentSrc
    function decoded(state: 'ready' | 'failed') {
      if (image.isConnected && source === image.currentSrc) {
        setPhotoState((previous) => previous === 'failed' ? previous : state)
      }
    }
    if (typeof image.decode !== 'function') { decoded('ready'); return }
    void image.decode().then(() => decoded('ready'), () => decoded('failed'))
  }

  return <figure className="place-figure">
    <div className="place-viewport" ref={viewport} aria-hidden="true" data-photo={ready} data-layered={Boolean(small)}>
      <div className="place-perspective"><div className="place-tilt">
        {small && asset.photo && <picture className="place-photo">
          <source media="(min-width: 768px) and (pointer: fine)" srcSet={`${base + small.path} ${small.width}w, ${base + asset.photo} ${asset.width}w`}
            sizes="(min-width: 928px) 896px, calc(100vw - 32px)" />
          <img src={base + small.path} srcSet={`${base + small.path} ${small.width}w`} sizes="100vw" alt=""
            width={small.width} height={small.height} decoding="async" fetchPriority="low"
            onLoad={(event) => reveal(event.currentTarget)} onError={() => setPhotoState('failed')} />
        </picture>}
        <img className="place-line" src={base + asset.art} alt="" width="400" height="180" decoding="async"
          fetchPriority="low" data-loaded={artLoaded} onLoad={() => setArtLoaded(true)} onError={() => setArtLoaded(false)} />
      </div></div>
    </div>
    {ready && asset.photo && <PlaceCredit asset={asset} language={language} />}
  </figure>
}

/** Mount inside an after-paint slot. Only the selected region can be requested. */
export default function RegionArt({ stateId, language }: { stateId: string; language: Language }) {
  const asset = useRegionManifest()?.[stateId]
  const photoAllowed = useSyncExternalStore(watchConnection, allowPhoto)
  return asset ? <Backdrop key={`${stateId}/${photoAllowed}`} asset={asset} language={language} photoAllowed={photoAllowed} /> : null
}
