export const resetSignalKey = 'mandi-pulse.reset'
const pendingPrefix = 'pending:'
let documentGeneration: string | null | undefined

function currentGeneration() {
  try {
    return localStorage.getItem(resetSignalKey)
  } catch {
    return undefined
  }
}

export function localDataIsCurrent() {
  const current = currentGeneration()
  // Keep in-memory preferences usable if storage is disabled.
  if (current === undefined) return true
  if (documentGeneration === undefined) documentGeneration = current
  return current === documentGeneration && !current?.startsWith(pendingPrefix)
}

export function watchLocalDataReset(restart: () => void) {
  let restarting = false
  function check() {
    const current = currentGeneration()
    if (restarting || current === undefined || current === documentGeneration || current?.startsWith(pendingPrefix)) return
    restarting = true
    restart()
  }
  function onStorage(event: StorageEvent) {
    if (event.key === resetSignalKey || event.key === null) check()
  }
  window.addEventListener('storage', onStorage)
  window.addEventListener('pageshow', check)
  window.addEventListener('focus', check)
  check()
  return () => {
    window.removeEventListener('storage', onStorage)
    window.removeEventListener('pageshow', check)
    window.removeEventListener('focus', check)
  }
}

function newGeneration() {
  const browserCrypto = globalThis.crypto
  if (typeof browserCrypto?.randomUUID === 'function') return browserCrypto.randomUUID()
  if (typeof browserCrypto?.getRandomValues === 'function') {
    const bytes = browserCrypto.getRandomValues(new Uint8Array(16))
    return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
}

export async function withLocalDataReset(clear: () => Promise<void>) {
  const previous = localStorage.getItem(resetSignalKey)
  const generation = newGeneration()
  const pending = pendingPrefix + generation
  // Invalidate every open document before deleting data. Keep a non-personal
  // generation so a suspended tab can detect a reset before its event arrives.
  localStorage.setItem(resetSignalKey, pending)
  try {
    await clear()
    if (localStorage.getItem(resetSignalKey) === pending) localStorage.setItem(resetSignalKey, generation)
  } catch (error) {
    if (localStorage.getItem(resetSignalKey) === pending) {
      if (previous === null) localStorage.removeItem(resetSignalKey)
      else localStorage.setItem(resetSignalKey, previous)
    }
    throw error
  }
}

export function reopenFirstView() {
  window.history.replaceState(null, '', import.meta.env.BASE_URL)
  window.location.reload()
}
