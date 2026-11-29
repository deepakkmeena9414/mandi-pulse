import { vi } from 'vitest'

vi.stubGlobal('fetch', () => {
  throw new Error('Network access is disabled in unit tests')
})
