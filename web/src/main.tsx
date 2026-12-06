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
  window.addEventListener('load', () => {
    void navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`).then((registration) => {
      shellUpdates.start(navigator.serviceWorker, registration)
    }).catch(() => {
      // Online comparisons remain usable when the browser disallows service workers.
    })
  }, { once: true })
}
