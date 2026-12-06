import { withLocalDataReset } from './local-data'
import { validatedCacheName, validatedV2CacheName } from './published'
import { installDismissedKey, settingsKey } from './settings'

export function clearLocalData() {
  return withLocalDataReset(async () => {
    if ('caches' in window) {
      await caches.delete(validatedCacheName)
      await caches.delete(validatedV2CacheName)
    }
    localStorage.removeItem(settingsKey)
    localStorage.removeItem(installDismissedKey)
  })
}
