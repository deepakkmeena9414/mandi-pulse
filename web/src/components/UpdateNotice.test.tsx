// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { en, type Messages } from '../i18n/en'
import { hi } from '../i18n/hi'
import { shellUpdates } from '../lib/shell-update'
import { UpdateNotice } from './UpdateNotice'

it.each([
  ['en', en, ['An app update is ready.', 'Checking open tabs…',
    'Finish editing your trip in any open tab, then try again.', 'Update and reload']],
  ['hi', hi, ['ऐप का नया संस्करण तैयार है।', 'खुले टैब जाँचे जा रहे हैं…',
    'खुले टैब में यात्रा की जानकारी पूरी करें, फिर दोबारा कोशिश करें।', 'अपडेट करें और फिर खोलें']],
] as const)('uses the typed %s messages for all update states', (_language, messages, wording) => {
  const keys = ['updateAvailable', 'updateChecking', 'updateBlocked', 'updateAccept'] as const satisfies readonly (keyof Messages)[]
  expect(keys.map((key) => messages[key])).toEqual(wording)
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const root = createRoot(host)
  const snapshot = vi.spyOn(shellUpdates, 'snapshot')
  try {
    for (const [index, status] of (['waiting', 'checking', 'blocked'] as const).entries()) {
      snapshot.mockReturnValue({ status, editorOpen: false })
      act(() => root.render(<UpdateNotice t={messages} />))
      expect(host.querySelector('p')?.textContent).toBe(wording[index])
      expect(host.querySelector('button')?.textContent).toBe(wording[3])
    }
  } finally {
    act(() => root.unmount())
    snapshot.mockRestore()
    vi.unstubAllGlobals()
  }
})
