import { useSyncExternalStore } from 'react'
import type { Language } from '../lib/contracts'
import { shellUpdates } from '../lib/shell-update'

const labels = {
  en: {
    available: 'An app update is ready.',
    checking: 'Checking open tabs…',
    blocked: 'Finish editing your trip in any open tab, then try again.',
    accept: 'Update and reload',
  },
  hi: {
    available: 'ऐप का नया संस्करण तैयार है।',
    checking: 'खुले टैब जाँचे जा रहे हैं…',
    blocked: 'खुले टैब में यात्रा की जानकारी पूरी करें, फिर दोबारा कोशिश करें।',
    accept: 'अपडेट करें और फिर खोलें',
  },
}

export function UpdateNotice({ language }: { language: Language }) {
  const { status, editorOpen } = useSyncExternalStore(shellUpdates.subscribe, shellUpdates.snapshot)
  if (status === 'idle') return null
  const text = labels[language]
  return <div className="notice refresh-notice">
    <p>{editorOpen || status === 'blocked' ? text.blocked : status === 'checking' ? text.checking : text.available}</p>
    <button className="button" disabled={editorOpen || status === 'checking'} onClick={shellUpdates.accept}>
      {text.accept}
    </button>
  </div>
}
