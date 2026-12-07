import { hiComparison } from './hi-comparison'
import { hiScreens } from './hi-screens'
import type { Messages } from './en'

export const hi: Messages = { ...hiComparison, ...hiScreens }
