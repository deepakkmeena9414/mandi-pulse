import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { shellUpdates } from './lib/shell-update'
import './styles.css'
import './vivid.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode><App /></StrictMode>,
)

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  const startWorker = () => {
    void navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`).then((registration) => {
      shellUpdates.start(navigator.serviceWorker, registration)
    }).catch(() => {
      // Online comparisons remain usable when the browser disallows service workers.
    })
  }
  if (import.meta.env.MODE === 'national' && !navigator.serviceWorker.controller) {
    let fallbackTimer: number | undefined
    let idleCallback: number | undefined
    const startColdWorker = () => {
      window.removeEventListener('mandi-comparison-painted', startColdWorker)
      window.removeEventListener('load', scheduleFallback)
      window.clearTimeout(fallbackTimer)
      if (idleCallback !== undefined) window.cancelIdleCallback(idleCallback)
      startWorker()
    }
    const scheduleFallback = () => {
      // Allow 12 s after load so the full throttled first comparison gets the connection first.
      fallbackTimer = window.setTimeout(() => {
        if (window.requestIdleCallback) {
          idleCallback = window.requestIdleCallback(startColdWorker, { timeout: 1_000 })
        } else {
          startColdWorker()
        }
      }, 12_000)
    }
    window.addEventListener('mandi-comparison-painted', startColdWorker, { once: true })
    if (document.readyState === 'complete') scheduleFallback()
    else window.addEventListener('load', scheduleFallback, { once: true })
  } else {
    window.addEventListener('load', startWorker, { once: true })
  }
}
