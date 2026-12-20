import { useEffect, useState } from 'react'
import { fill } from '../i18n/fill'
import type { District, Quote, ReleaseBundle } from '../lib/contracts'
import type { V2SelectionSnapshot } from '../lib/published-v2'
import { CoverageDate } from './NationalDated'
import { loadV2Comparison } from '../lib/v2-reader'
import { asManifest } from '../lib/national-manifest'
import type { NationalProps } from './NationalFlow'
import { Today } from './Today'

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
      crops, districts, vehicles: entry.catalogue.vehicles, boundaryPath: '', rulesPath: '',
      geographyAttribution: network.anchorSource ? {
        text: '© OpenStreetMap contributors', licence: 'ODbL 1.0', url: 'https://www.openstreetmap.org/copyright',
      } : null },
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
  pending, retry, missingDistrict, changeArea, changeCrop, chooseDistrict, selectCrop, openGross }: NationalProps & {
    snapshot: V2SelectionSnapshot
    pending: boolean
    retry?: () => void
    missingDistrict?: string
    changeArea: () => void
    changeCrop: () => void
    chooseDistrict: (id: string) => void
    selectCrop: (id: string) => void
    openGross: (id: string) => void
  }) {
  const { comparison } = snapshot
  const { entry, state } = comparison
  const { release, district, crop } = comparisonView(snapshot)
  const stateInfo = entry.catalogue.states.find(({ id }) => id === state.stateId)
  const detail = /^#\/mandi\/([a-z0-9_-]+)(?:\?from=(map|ranked))?$/.exec(route)
  const detailId = detail?.[1]
  const view = route === '#/map' || detail?.[2] === 'map' ? 'map' : route === '#/ranked' || detail?.[2] === 'ranked' ? 'ranked' : route === '#/alerts' ? 'alerts' : 'today'
  const [confirmedEntry, setConfirmedEntry] = useState<typeof entry>()
  useEffect(() => {
    if (!import.meta.env.PROD || view !== 'today' || detailId || pending ||
      !('serviceWorker' in navigator) || navigator.serviceWorker.controller) return
    let active = true
    let painted = 0
    let install = 0
    const frame = requestAnimationFrame(() => {
      // Let layout discover the active fonts and give the comparison a frame before installing.
      painted = requestAnimationFrame(() => {
        void document.fonts.ready.then(() => {
          if (!active) return
          // Start in the next task, after the frame's paint callbacks have finished.
          install = window.setTimeout(() => window.dispatchEvent(new Event('mandi-comparison-painted')), 0)
        })
      })
    })
    return () => {
      active = false
      cancelAnimationFrame(frame)
      cancelAnimationFrame(painted)
      window.clearTimeout(install)
    }
  }, [view, detailId, pending])
  useEffect(() => {
    let active = true
    if (view === 'alerts' && !offline && !pending && !snapshot.saved) {
      void loadV2Comparison().then((reader) => reader.recheckHealth(entry)).then((report) => {
        if (active && report?.dueSlot.status === 'ok') setConfirmedEntry(entry)
      }).catch(() => {})
    }
    return () => {
      active = false
      setConfirmedEntry(undefined)
    }
  }, [view, offline, pending, snapshot.saved, entry])
  const failedAttempt = entry.health?.dueSlot.status === 'failed' || entry.health?.dueSlot.status === 'late'
  return <div className="national national-area stack">
    {pending && <p className="sr-only" role="status">{t.loading}</p>}
    {snapshot.cacheUnavailable && <p className="notice" role="status">{t.offlineStorage}</p>}
    {(snapshot.saved || failedAttempt || retry) && <div className="notice refresh-notice" role="status">
      {missingDistrict && <p>{fill(t.districtNotSaved, { district: missingDistrict })}</p>}
      <p>{snapshot.saved ? snapshot.error && !offline && snapshot.error.code !== 'unavailable' ? t.invalidSaved : t.savedQuotes : t.updateFailed}</p>
      {retry && !offline && <button className="button" onClick={retry}>{t.retry}</button>}
    </div>}
    <Today key={`${district.id}/${crop.id}`} {...{
      release, district, crop, settings, changeArea, changeCrop, selectCrop, format, t, currentDate, now, detailId, view,
      saveTrip: (trip) => update({ trip }),
      saveLot: (lot) => update({ lot }),
      changeAlert: (trip, alertWhenPays) => update({ trip, alertWhenPays }),
      focusLot: route === '#/confirm-lot',
      national: comparison,
      saved: offline || snapshot.saved,
      refreshFailed: failedAttempt || Boolean(retry),
      nationalCheckConfirmed: !offline && !pending && !snapshot.saved && confirmedEntry === entry,
      gross: stateInfo?.hasGross ? () => openGross(state.stateId) : undefined,
      nearbyDistrict: chooseDistrict,
    }} />
    <CoverageDate {...{ entry, currentDate, format, t }} saved={snapshot.saved || offline} />
  </div>
}
