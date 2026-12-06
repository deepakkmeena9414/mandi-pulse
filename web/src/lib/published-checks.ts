type Check = (value: unknown) => boolean
export type Fields = Record<string, Check>

export function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

const shape = (fields: Fields): Check => (value) =>
  record(value) && Object.entries(fields).every(([key, check]) => Object.hasOwn(value, key) && check(value[key]))
const list = (check: Check): Check => (value) => Array.isArray(value) && value.every(check)
const nullable = (check: Check): Check => (value) => value === null || check(value)
const literal = (...allowed: unknown[]): Check => (value) => allowed.includes(value)
const string: Check = (value) => typeof value === 'string' && value.trim().length > 0
const httpsUrl: Check = (value) => {
  if (typeof value !== 'string') return false
  try {
    return new URL(value).protocol === 'https:'
  } catch {
    return false
  }
}
export const id = (value: unknown): value is string => typeof value === 'string' && /^[a-z0-9][a-z0-9_-]*$/.test(value)
const numeric = (min: number, max = Infinity): Check => (value) =>
  typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max
const integer = (min: number, max = Infinity): Check => (value) => Number.isInteger(value) && numeric(min, max)(value)
const count = integer(0)
const date = (value: unknown): value is string =>
  typeof value === 'string' && /^\d{4}-\d\d-\d\d$/.test(value) &&
  Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value
const timestamp: Check = (value) => typeof value === 'string' &&
  /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$/.test(value) &&
  date(value.slice(0, 10)) && Number.isFinite(Date.parse(value))
const tuple = (...checks: Check[]): Check => (value) =>
  Array.isArray(value) && value.length === checks.length && checks.every((check, index) => check(value[index]))
const coordinates = tuple(numeric(-180, 180), numeric(-90, 90))
const names: Check = (value) => shape({ en: string, hi: string })(value) &&
  record(value) && (!Object.hasOwn(value, 'pa') || string(value.pa))
const identity = { id, names }
const place: Check = (value) => record(value) && shape(identity)(value) &&
  (!Object.hasOwn(value, 'searchAliases') || list(string)(value.searchAliases))
const lot = { variety: string, grade: string }
const prices: Check = (value) => record(value) &&
  typeof value.min === 'number' && Number.isFinite(value.min) && value.min >= 0 &&
  typeof value.modal === 'number' && Number.isFinite(value.modal) && value.modal >= Math.max(100, value.min) &&
  typeof value.max === 'number' && Number.isFinite(value.max) && value.max >= value.modal

export class InvalidBundle extends Error {
  constructor() { super('Invalid or incompatible published data') }
}

export function requireValid(condition: unknown): asserts condition {
  if (!condition) throw new InvalidBundle()
}

function validate<T>(value: unknown, fields: Fields): T {
  requireValid(shape(fields)(value))
  return value as T
}

function unique<T>(items: readonly T[], key: (item: T) => string) {
  requireValid(new Set(items.map(key)).size === items.length)
}

export const publishedChecks = {
  shape, list, nullable, literal, string, httpsUrl, numeric, integer, count, date, timestamp, tuple,
  coordinates, names, identity, place, lot, prices, validate, unique,
}
