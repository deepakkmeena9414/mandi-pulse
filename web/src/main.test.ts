// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { shellUpdates } from './lib/shell-update'

vi.mock('react-dom/client', () => ({ createRoot: () => ({ render: vi.fn() }) }))
vi.mock('./App', () => ({ App: () => null }))
vi.mock('./lib/shell-update', () => ({ shellUpdates: { start: vi.fn() } }))

const registration = {}
const serviceWorker = { controller: null, register: vi.fn().mockResolvedValue(registration) }
const fireLoad = () => window.dispatchEvent(new Event('load'))
const fireComparisonPaint = () => window.dispatchEvent(new Event('mandi-comparison-painted'))

beforeEach(() => {
  vi.resetModules()
  vi.useFakeTimers()
  vi.stubEnv('PROD', true)
  vi.stubEnv('BASE_URL', '/mandi-pulse/')
  vi.spyOn(document, 'readyState', 'get').mockReturnValue('loading')
  vi.stubGlobal('navigator', { serviceWorker })
  vi.stubGlobal('requestIdleCallback', undefined)
  document.body.innerHTML = '<div id="root"></div>'
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.clearAllMocks()
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  document.body.replaceChildren()
})

it('registers once at the idle fallback when a cold national comparison never paints', async () => {
  vi.stubEnv('MODE', 'national')
  const requestIdleCallback = vi.fn<typeof window.requestIdleCallback>()
  vi.stubGlobal('requestIdleCallback', requestIdleCallback)
  vi.stubGlobal('cancelIdleCallback', vi.fn())
  await import('./main')

  await vi.advanceTimersByTimeAsync(12_000)
  expect(requestIdleCallback).not.toHaveBeenCalled()
  fireLoad()
  await vi.advanceTimersByTimeAsync(11_999)
  expect(requestIdleCallback).not.toHaveBeenCalled()
  await vi.advanceTimersByTimeAsync(1)
  expect(requestIdleCallback).toHaveBeenCalledWith(expect.any(Function), { timeout: 1_000 })
  expect(serviceWorker.register).not.toHaveBeenCalled()

  requestIdleCallback.mock.calls[0]![0]({ didTimeout: true, timeRemaining: () => 0 })
  fireComparisonPaint()
  await vi.runAllTimersAsync()
  expect(serviceWorker.register).toHaveBeenCalledExactlyOnceWith('/mandi-pulse/sw.js')
  expect(shellUpdates.start).toHaveBeenCalledExactlyOnceWith(serviceWorker, registration)
})

it('registers once on the cold national comparison paint and skips the fallback', async () => {
  vi.stubEnv('MODE', 'national')
  await import('./main')

  fireLoad()
  expect(serviceWorker.register).not.toHaveBeenCalled()
  fireComparisonPaint()
  expect(serviceWorker.register).toHaveBeenCalledExactlyOnceWith('/mandi-pulse/sw.js')
  fireComparisonPaint()
  await vi.advanceTimersByTimeAsync(13_000)
  expect(serviceWorker.register).toHaveBeenCalledTimes(1)
})

it('uses the national fallback timer if the browser has no idle callback', async () => {
  vi.stubEnv('MODE', 'national')
  await import('./main')

  fireLoad()
  await vi.advanceTimersByTimeAsync(12_000)
  expect(serviceWorker.register).toHaveBeenCalledExactlyOnceWith('/mandi-pulse/sw.js')
  fireComparisonPaint()
  expect(serviceWorker.register).toHaveBeenCalledTimes(1)
})

it('keeps pilot registration on load only', async () => {
  vi.stubEnv('MODE', 'production')
  await import('./main')

  fireComparisonPaint()
  expect(serviceWorker.register).not.toHaveBeenCalled()
  fireLoad()
  expect(serviceWorker.register).toHaveBeenCalledExactlyOnceWith('/mandi-pulse/sw.js')
  fireLoad()
  await vi.advanceTimersByTimeAsync(13_000)
  expect(serviceWorker.register).toHaveBeenCalledTimes(1)
})
