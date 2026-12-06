import { withLocalDataReset } from './local-data'
import { validatedCacheName } from './published'
import { installDismissedKey, settingsKey } from './settings'

export function clearLocalData() {
  return withLocalDataReset(async () => {
    if ('caches' in window) await caches.delete(validatedCacheName)
    localStorage.removeItem(settingsKey)
    localStorage.removeItem(installDismissedKey)
  })
}
