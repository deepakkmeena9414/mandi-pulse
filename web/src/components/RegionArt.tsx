import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { Language } from '../lib/contracts'
import type { ManifestLookup } from '../lib/cached-region'
import { readCachedRegion } from '../lib/cached-artwork'
import type { CachedRegion } from '../lib/cached-artwork'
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

function Backdrop({ asset, language, photoAllowed, cached }: {
  asset: RegionAsset; language: Language; photoAllowed: boolean; cached?: CachedRegion
}) {
  const viewport = useRef<HTMLDivElement>(null)
  const [photoState, setPhotoState] = useState<'pending' | 'ready' | 'failed'>('pending')
  const [artLoaded, setArtLoaded] = useState(false)
  const small = photoAllowed && photoState !== 'failed' && asset.photo ? asset.photoSmall : undefined
  const photo = small && (cached ? cached.photo : base + small.path)
  const art = cached ? cached.art : base + asset.art
  const ready = Boolean(photo && photoState === 'ready')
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
    <div className="place-viewport" ref={viewport} aria-hidden="true" data-photo={ready} data-layered={Boolean(photo)}>
      <div className="place-perspective"><div className="place-tilt">
        {photo && small && asset.photo && <picture className="place-photo">
          {!cached && <source media="(min-width: 768px) and (pointer: fine)" srcSet={`${photo} ${small.width}w, ${base + asset.photo} ${asset.width}w`}
            sizes="(min-width: 928px) 896px, (min-width: 880px) calc(100vw - 32px), calc(34rem - 32px)" />}
          <img src={photo} srcSet={cached ? undefined : `${photo} ${small.width}w`} sizes="100vw" alt=""
            width={small.width} height={small.height} decoding="async" fetchPriority="low"
            onLoad={(event) => reveal(event.currentTarget)} onError={() => setPhotoState('failed')} />
        </picture>}
        {art && <img className="place-line" src={art} alt="" width="400" height="180" decoding="async"
          fetchPriority="low" data-loaded={artLoaded} onLoad={() => setArtLoaded(true)} onError={() => setArtLoaded(false)} />}
      </div></div>
    </div>
    {ready && asset.photo ? <PlaceCredit asset={asset} language={language} /> :
      cached && <figcaption className="chip welcome-place">{asset.place[language]}</figcaption>}
  </figure>
}

/** Mount inside an after-paint slot. Only the selected region can be requested. */
export default function RegionArt({ stateId, language, cacheOnly }: {
  stateId: string; language: Language; cacheOnly?: ManifestLookup
}) {
  const asset = useRegionManifest(!cacheOnly)?.[stateId]
  const photoAllowed = useSyncExternalStore(watchConnection, allowPhoto)
  const [cached, setCached] = useState<{ stateId: string; data: CachedRegion }>()
  useEffect(() => {
    if (!cacheOnly) return undefined
    const worker = navigator.serviceWorker
    let request: AbortController
    const load = () => {
      request = new AbortController()
      const { signal } = request
      const controller = worker?.controller
      const read = async () => {
        if (controller && controller.state !== 'activated') return
        const data = await readCachedRegion(cacheOnly, stateId, photoAllowed)
        if (!signal.aborted) setCached(data && { stateId, data })
      }
      // Control can change before the worker marks its shell as active.
      if (controller?.state === 'activating') {
        controller.addEventListener('statechange', read, { once: true, signal })
      } else void read()
    }
    const refresh = () => {
      request.abort()
      setCached(undefined)
      load()
    }
    worker?.addEventListener('controllerchange', refresh)
    load()
    return () => {
      request.abort()
      worker?.removeEventListener('controllerchange', refresh)
    }
  }, [cacheOnly, stateId, photoAllowed])
  if (cacheOnly) {
    const data = cached?.stateId === stateId ? cached.data : undefined
    return data ? <Backdrop key={`${stateId}/${photoAllowed}`} asset={data.asset} language={language} photoAllowed={photoAllowed} cached={data} />
      : null
  }
  return asset ? <Backdrop key={`${stateId}/${photoAllowed}`} asset={asset} language={language} photoAllowed={photoAllowed} /> : null
}
