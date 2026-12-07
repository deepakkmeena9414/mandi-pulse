import type { Messages } from './en'

export { en } from './en'

let hindiMessages: Promise<Messages> | undefined
export function loadHindi() {
  return hindiMessages ??= import('./hi').then(({ hi }) => hi)
}
