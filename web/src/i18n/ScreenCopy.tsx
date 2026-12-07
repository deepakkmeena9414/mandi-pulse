import { use } from 'react'
import type { ReactNode } from 'react'
import type { Language } from '../lib/contracts'
import type { Messages } from './en'
import type { ComparisonMessages } from './en-comparison'
import type { ScreenMessages } from './en-screens'

const pending: Partial<Record<Language, Promise<ScreenMessages>>> = {}
function loadScreenCopy(language: Language) {
  return pending[language] ??= language === 'hi'
    ? import('./hi-screens').then(({ hiScreens }) => hiScreens)
    : import('./en-screens').then(({ enScreens }) => enScreens)
}

/** The national comparison holds only the copy that it can render itself. */
export function ScreenCopy({ t, language, children }: {
  t: ComparisonMessages | Messages
  language: Language
  children: (messages: Messages) => ReactNode
}) {
  // The pilot already loads full messages.
  if ('outlookWait' in t) return children(t)
  if (import.meta.env.MODE !== 'national') throw new Error('Pilot screen copy is missing')
  return children({ ...t, ...use(loadScreenCopy(language)) })
}
