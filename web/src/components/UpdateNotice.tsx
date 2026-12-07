import { useSyncExternalStore } from 'react'
import type { WelcomeMessages as Messages } from '../i18n/welcome'
import { shellUpdates } from '../lib/shell-update'

export function UpdateNotice({ t }: { t: Messages }) {
  const { status, editorOpen } = useSyncExternalStore(shellUpdates.subscribe, shellUpdates.snapshot)
  if (status === 'idle') return null
  return <div className="notice refresh-notice">
    <p>{editorOpen || status === 'blocked' ? t.updateBlocked : status === 'checking' ? t.updateChecking : t.updateAvailable}</p>
    <button className="button" disabled={editorOpen || status === 'checking'} onClick={shellUpdates.accept}>
      {t.updateAccept}
    </button>
  </div>
}
