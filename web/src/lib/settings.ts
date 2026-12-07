import type { Language, Lot } from './contracts'
import { localDataIsCurrent } from './local-data'
import { DEFAULT_LOAD_QUINTALS, DEFAULT_MINIMUM_GAIN_PER_TRIP, isInRange } from './trip'

export type Theme = 'system' | 'light' | 'dark'
export interface MarketOverride {
  oneWayKm?: number
  feePct?: number
}

export interface TripSettings {
  vehicleId: string
  loadQuintals: number
  minimumGainPerTrip: number
  rates: Record<string, number>
  overridesByDistrict: Record<string, Record<string, MarketOverride>>
}

export interface SavedLot extends Lot {
  cropId: string
  districtId: string
  confirmed: boolean
}

export interface Settings {
  language: Language
  theme: Theme
  textScale: 100 | 115 | 130
  alertWhenPays: boolean
  stateId?: string | null
  nationalLanguageChosen?: boolean
  cropId: string | null
  districtId: string | null
  trip: TripSettings
  lot: SavedLot | null
}

export const settingsKey = 'mandi-pulse.settings.v1'
export const installDismissedKey = 'mandi-pulse.install-dismissed'
const initial: Settings = {
  language: import.meta.env.MODE === 'national' ? 'hi' : 'en', theme: 'light', textScale: 100, alertWhenPays: true, cropId: null, districtId: null, lot: null,
  trip: {
    vehicleId: 'tractor', loadQuintals: DEFAULT_LOAD_QUINTALS,
    minimumGainPerTrip: DEFAULT_MINIMUM_GAIN_PER_TRIP, rates: {}, overridesByDistrict: {},
  },
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function numberInRange(value: unknown, min: number, max = Infinity) {
  return typeof value === 'number' && isInRange(value, min, max) ? value : undefined
}

export function loadSettings(): Settings {
  if (!localDataIsCurrent()) return initial
  try {
    const raw: unknown = JSON.parse(window.localStorage.getItem(settingsKey) ?? 'null')
    if (!isObject(raw)) return initial
    const lot = isObject(raw.lot) ? raw.lot : {}
    const trip = isObject(raw.trip) ? raw.trip : {}
    const rates = isObject(trip.rates) ? trip.rates : {}
    const overridesByDistrict = isObject(trip.overridesByDistrict) ? trip.overridesByDistrict : {}
    return {
      language: raw.language === 'hi' || raw.language === 'en' ? raw.language : initial.language,
      theme: raw.theme === 'dark' || (raw.theme === 'system' && raw.matchPhoneTheme === true) ? raw.theme : 'light',
      textScale: raw.textScale === 115 || raw.textScale === 130 ? raw.textScale : 100,
      alertWhenPays: raw.alertWhenPays !== false,
      ...(typeof raw.stateId === 'string' ? { stateId: raw.stateId } : {}),
      ...(raw.nationalLanguageChosen === true ? { nationalLanguageChosen: true } : {}),
      cropId: typeof raw.cropId === 'string' ? raw.cropId : null,
      districtId: typeof raw.districtId === 'string' ? raw.districtId : null,
      lot: typeof lot.cropId === 'string' && typeof lot.districtId === 'string'
        && typeof lot.variety === 'string' && typeof lot.grade === 'string'
        ? { cropId: lot.cropId, districtId: lot.districtId, variety: lot.variety, grade: lot.grade, confirmed: lot.confirmed === true }
        : null,
      trip: {
        vehicleId: typeof trip.vehicleId === 'string' ? trip.vehicleId : initial.trip.vehicleId,
        loadQuintals: numberInRange(trip.loadQuintals, 0) || initial.trip.loadQuintals,
        minimumGainPerTrip: numberInRange(trip.minimumGainPerTrip, 0) ?? initial.trip.minimumGainPerTrip,
        rates: Object.fromEntries(Object.entries(rates).flatMap(([id, value]) => {
          const rate = numberInRange(value, 0)
          return rate === undefined ? [] : [[id, rate]]
        })),
        overridesByDistrict: Object.fromEntries(Object.entries(overridesByDistrict).flatMap(([district, markets]) =>
          isObject(markets) ? [[district, Object.fromEntries(Object.entries(markets).flatMap(([mandi, values]) =>
            isObject(values) ? [[mandi, {
              oneWayKm: numberInRange(values.oneWayKm, 0),
              feePct: numberInRange(values.feePct, 0, 100),
            }]] : [],
          ))]] : [],
        )),
      },
    }
  } catch {
    return initial
  }
}

export function saveSettings(settings: Settings) {
  if (!localDataIsCurrent()) return false
  try {
    window.localStorage.setItem(settingsKey, JSON.stringify({ ...settings, matchPhoneTheme: settings.theme === 'system' }))
    return true
  } catch {
    return false
  }
}
