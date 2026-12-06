import type { District, Manifest, Quote, ReleaseBundle } from '../lib/contracts'
import type { V2Entry, V2SelectionSnapshot } from '../lib/published-v2'
import { CoverageDate } from './NationalDated'
import type { NationalProps } from './NationalFlow'
import { Today } from './Today'

export function asManifest({ pointer }: V2Entry): Manifest {
  return { ...pointer, schemaVersion: 1, sourceUpdatedAt: null }
}

/** View adapter for the existing comparison UI and exact-lot trip calculation. */
function comparisonView({ comparison }: V2SelectionSnapshot) {
  const { entry, state, district: network, cropId, observations, availableCrops } = comparison
  const manifest = asManifest(entry)
  const { releaseId, arrivalDate } = manifest
  const shard = { schemaVersion: 1, releaseId } as const
  const districts: District[] = state.districts.map((district) => ({
    ...district, stateId: state.stateId, anchor: district.id === network.districtId ? network.anchor : null,
    neighbourIds: district.id === network.districtId ? network.neighbourIds : [],
  }))
  const district = districts.find(({ id }) => id === network.districtId)!
  const crops = state.crops.map((crop) => ({ ...crop, stateIds: [state.stateId] }))
  const current = observations.filter(({ carriedForward }) => !carriedForward).map((row): Quote =>
    ({ ...row, carriedForward: undefined }))
  const carried = observations.filter(({ carriedForward }) => carriedForward).map((row) =>
    ({ ...row, carriedForward: true as const }))
  const release: ReleaseBundle = {
    manifest,
    catalogue: { ...shard, states: entry.catalogue.states.map((state) => ({ ...state, sourceLabel: state.sourceLabels[0] ?? state.names.en })),
      crops, districts, vehicles: entry.catalogue.vehicles, boundaryPath: '', rulesPath: '' },
    boundaries: { ...shard, type: 'FeatureCollection', features: [] },
    rules: { ...shard, ...entry.catalogue.rules, validatedRoutes: network.validatedRoutes },
    markets: { [state.stateId]: { ...shard, markets: network.markets.filter(({ channel }) => channel === 'wholesale') } },
    routes: { [district.id]: { ...shard, districtId: district.id, anchor: district.anchor,
      routes: network.routes.map((route) => ({ ...route, destinationMethod: route.destinationMethod ?? undefined })) } },
    quotes: [{ ...shard, stateId: state.stateId, cropId, arrivalDate, quotes: current, carriedQuotes: carried,
      availableCropIds: availableCrops.map(({ id }) => id),
      lastQuoteDate: network.availability.find((item) => item.cropId === cropId)?.lastQuoteDate }],
  }
  return { release, district, crop: crops.find(({ id }) => id === cropId)! }
}

export function NationalToday({ snapshot, currentDate, now, format, t, settings, route, offline, update,
  pending, retry, changeArea, chooseDistrict, selectCrop, openGross }: NationalProps & {
    snapshot: V2SelectionSnapshot
    pending: boolean
    retry?: () => void
    changeArea: () => void
    chooseDistrict: (id: string) => void
    selectCrop: (id: string) => void
    openGross: (id: string) => void
  }) {
  const { comparison } = snapshot
  const { entry, state } = comparison
  const { release, district, crop } = comparisonView(snapshot)
  const stateInfo = entry.catalogue.states.find(({ id }) => id === state.stateId)
  const detail = /^#\/mandi\/([a-z0-9_-]+)(\?from=map)?$/.exec(route)
  const detailId = detail?.[1]
  const view = route === '#/map' || detail?.[2] ? 'map' : route === '#/alerts' ? 'alerts' : 'today'
  const failedAttempt = entry.health?.dueSlot.status === 'failed' || entry.health?.dueSlot.status === 'late'
  return <div className="national national-area stack">
    <CoverageDate {...{ entry, currentDate, format, t }} saved={snapshot.saved || offline} />
    {pending && <p className="sr-only" role="status">{t.loading}</p>}
    {snapshot.cacheUnavailable && <p className="notice" role="status">{t.offlineStorage}</p>}
    {(snapshot.saved || failedAttempt || retry) && <div className="notice refresh-notice" role="status">
      <p>{snapshot.saved ? snapshot.error && !offline && snapshot.error.code !== 'unavailable' ? t.invalidSaved : t.savedQuotes : t.updateFailed}</p>
      {retry && !offline && <button className="button" onClick={retry}>{t.retry}</button>}
    </div>}
    <Today key={`${district.id}/${crop.id}`} {...{
      release, district, crop, settings, changeArea, selectCrop, format, t, currentDate, now, detailId, view,
      saveTrip: (trip) => update({ trip }),
      saveLot: (lot) => update({ lot }),
      changeAlert: (trip, alertWhenPays) => update({ trip, alertWhenPays }),
      focusLot: route === '#/confirm-lot',
      national: comparison,
      gross: stateInfo?.hasGross ? () => openGross(state.stateId) : undefined,
      nearbyDistrict: chooseDistrict,
    }} />
  </div>
}
