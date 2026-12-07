import { useEffect, useState } from 'react'
import road from '../art/road-to-mandi.svg?no-inline'
import grain from '../art/grain-in-hands.svg?no-inline'
import yard from '../art/mandi-yard.svg?no-inline'
import crop from '../art/crop-growing.svg?no-inline'

const scenes = { road, grain, yard, crop }

export default function Scene({ name }: { name: keyof typeof scenes }) {
  const url = scenes[name]
  const [svg, setSvg] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const worker = navigator.serviceWorker
    const load = async () => {
      try {
        const response = await fetch(url, { signal: controller.signal, mode: 'same-origin', redirect: 'error' })
        if (!response.ok || !response.headers.get('content-type')?.startsWith('image/svg+xml')) return
        const svg = await response.text()
        if (!controller.signal.aborted) setSvg(svg)
      } catch { /* The scene is optional, including offline. */ }
    }
    void load()
    // The first scene may arrive before the installer claims this page.
    worker?.addEventListener('controllerchange', load)
    return () => {
      controller.abort()
      worker?.removeEventListener('controllerchange', load)
    }
  }, [url])
  // Only these four build-owned, fingerprinted SVGs are inserted inline.
  return svg ? <div className="scene-svg" aria-hidden="true" dangerouslySetInnerHTML={{ __html: svg }} /> : null
}
