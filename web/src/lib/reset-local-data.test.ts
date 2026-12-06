// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { release } from '../../fixtures/nov-29'

beforeEach(() => { vi.resetModules() })

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'serviceWorker')
  localStorage.clear()
})

it('clears only preferences and validated saved data, keeping the shell and registration', async () => {
  const { clearLocalData } = await import('./reset-local-data')
  vi.stubEnv('BASE_URL', '/mandi-pulse/')
  const scope = new URL('/mandi-pulse/', location.origin).href
  const unregister = vi.fn().mockResolvedValue(true)
  const getRegistration = vi.fn().mockResolvedValue({ scope, unregister })
  Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: { getRegistration } })
  const names = new Set([
    'mandi-pulse-validated-v1', 'mandi-pulse-validated-v2', 'mandi-pulse-shell-0123456789abcdef', 'mandi-pulse-shell-fedcba9876543210',
    'another-app', 'mandi-pulse-shell-unrelated',
  ])
  vi.stubGlobal('caches', {
    keys: async () => [...names],
    delete: async (name: string) => names.delete(name),
  })
  localStorage.setItem('mandi-pulse.settings.v1', '{}')
  localStorage.setItem('mandi-pulse.install-dismissed', '1')
  localStorage.setItem('other-site-settings', 'untouched')

  await clearLocalData()

  expect([...names]).toEqual([
    'mandi-pulse-shell-0123456789abcdef', 'mandi-pulse-shell-fedcba9876543210', 'another-app', 'mandi-pulse-shell-unrelated',
  ])
  expect(localStorage.getItem('mandi-pulse.settings.v1')).toBeNull()
  expect(localStorage.getItem('mandi-pulse.install-dismissed')).toBeNull()
  expect(localStorage.getItem('other-site-settings')).toBe('untouched')
  expect(getRegistration).not.toHaveBeenCalled()
  expect(unregister).not.toHaveBeenCalled()
})

it.each([
  ['with randomUUID', () => globalThis.crypto, /^[a-f0-9-]{36}$/],
  ['without randomUUID', () => ({ getRandomValues: crypto.getRandomValues.bind(crypto) }), /^[a-f0-9]{32}$/],
  ['without either crypto method', () => ({}), /^[a-z0-9]+-[a-z0-9]*$/],
] as const)('clears data and rejects stale writes before the storage event %s', async (_label, availableCrypto, markerPattern) => {
  vi.stubGlobal('crypto', availableCrypto())
  const { resetSignalKey } = await import('./local-data')
  localStorage.setItem(resetSignalKey, 'previous-generation')
  const { loadSettings, saveSettings, settingsKey } = await import('./settings')
  const { clearLocalData } = await import('./reset-local-data')
  const oldSettings = { ...loadSettings(), districtId: 'hoshiarpur', cropId: 'radish',
    trip: { ...loadSettings().trip, loadQuintals: 17 } }
  expect(saveSettings(oldSettings)).toBe(true)
  await clearLocalData()

  const marker = localStorage.getItem(resetSignalKey)
  expect(marker).not.toBe('previous-generation')
  expect(marker).toMatch(markerPattern)
  expect(saveSettings({ ...oldSettings, textScale: 115 })).toBe(false)
  expect(localStorage.getItem(settingsKey)).toBeNull()
  vi.resetModules()
  const freshTab = await import('./settings')
  expect(freshTab.loadSettings()).toMatchObject({ cropId: null, districtId: null, lot: null })
  expect(freshTab.saveSettings({ ...freshTab.loadSettings(), textScale: 115 })).toBe(true)
})

it('drops a price copy whose cache handle arrives after the reset', async () => {
  const { loadCatalogue } = await import('./published')
  const { clearLocalData } = await import('./reset-local-data')
  const put = vi.fn()
  let releaseCache!: () => void
  let didOpen!: () => void
  const opening = new Promise<void>((resolve) => { didOpen = resolve })
  vi.stubGlobal('caches', {
    keys: async () => ['mandi-pulse-validated-v1'],
    delete: vi.fn().mockResolvedValue(true),
    open: () => new Promise((resolve) => {
      releaseCache = () => resolve({ put })
      didOpen()
    }),
  })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(release.catalogue)))
  const load = loadCatalogue(release.manifest)
  await opening
  await clearLocalData()
  releaseCache()
  expect(await load).toEqual(release.catalogue)
  expect(put).not.toHaveBeenCalled()
})

it('restarts a listening document once the cross-tab reset completes', async () => {
  const { localDataIsCurrent, resetSignalKey, watchLocalDataReset } = await import('./local-data')
  const { clearLocalData } = await import('./reset-local-data')
  expect(localDataIsCurrent()).toBe(true)
  const restart = vi.fn()
  const unsubscribe = watchLocalDataReset(restart)
  const signal = (key: string) => window.dispatchEvent(new StorageEvent('storage', { key, storageArea: localStorage }))
  let finishDeletion!: (deleted: boolean) => void
  vi.stubGlobal('caches', {
    delete: (name: string) => name === 'mandi-pulse-validated-v1'
      ? new Promise<boolean>((resolve) => { finishDeletion = resolve }) : Promise.resolve(true),
  })

  try {
    const reset = clearLocalData()
    signal(resetSignalKey)
    expect(localDataIsCurrent()).toBe(false)
    expect(restart).not.toHaveBeenCalled()
    finishDeletion(true)
    await reset
    signal('other-app')
    expect(restart).not.toHaveBeenCalled()
    signal(resetSignalKey)
    expect(restart).toHaveBeenCalledOnce()
  } finally {
    unsubscribe()
  }
})
