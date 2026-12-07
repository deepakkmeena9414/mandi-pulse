import { enComparison } from './en-comparison'
import { enScreens } from './en-screens'
import type { ComparisonMessages } from './en-comparison'
import type { ScreenMessages } from './en-screens'

export type Messages = ComparisonMessages & ScreenMessages

export const en: Messages = { ...enComparison, ...enScreens }
