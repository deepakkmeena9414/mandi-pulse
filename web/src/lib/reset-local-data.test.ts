// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { clearLocalData } from './reset-local-data'

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'serviceWorker')
  localStorage.clear()
})

it.each([true, false])('clears only app data and matches the exact worker scope (%s)', async (exactScope) => {
  vi.stubEnv('BASE_URL', '/mandi-pulse/')
  const scope = new URL('/mandi-pulse/', location.origin).href
  const unregister = vi.fn().mockResolvedValue(true)
  const getRegistration = vi.fn().mockResolvedValue({ scope: exactScope ? scope : location.origin + '/', unregister })
  Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: { getRegistration } })
  const names = new Set([
    'mandi-pulse-validated-v1', 'mandi-pulse-shell-0123456789abcdef', 'mandi-pulse-shell-fedcba9876543210',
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

  expect([...names]).toEqual(['another-app', 'mandi-pulse-shell-unrelated'])
  expect(localStorage.getItem('mandi-pulse.settings.v1')).toBeNull()
  expect(localStorage.getItem('mandi-pulse.install-dismissed')).toBeNull()
  expect(localStorage.getItem('other-site-settings')).toBe('untouched')
  expect(getRegistration).toHaveBeenCalledWith(scope)
  expect(unregister).toHaveBeenCalledTimes(Number(exactScope))
})
