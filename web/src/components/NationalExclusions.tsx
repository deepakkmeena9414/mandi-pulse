import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import type { ComparisonMessages as Messages } from '../i18n/en-comparison'
import type { V2State, V2StateHealth } from '../lib/contracts'
import type { V2Entry } from '../lib/published-v2'
import { loadV2Details } from '../lib/v2-reader'
import { matchesChoice } from './NationalChoices'

export type Exclusions = V2StateHealth['exclusions'] | 'error'

export default function NationalExclusions({ entry, state, exclusions, update, trigger, t }: {
  entry: V2Entry
  state: V2State
  exclusions?: Exclusions
  update: (entry: V2Entry, state: V2State, exclusions: Exclusions) => void
  trigger: RefObject<HTMLButtonElement | null>
  t: Messages
}) {
  const [query, setQuery] = useState('')
  const [attempt, setAttempt] = useState(0)
  const focusedRetry = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    let active = true
    const show = (value: Exclusions) => { if (active) update(entry, state, value) }
    void loadV2Details().then((reader) => reader.loadStateHealth(entry, state))
      .then(({ exclusions }) => show(exclusions), () => show('error'))
    return () => { active = false }
  }, [entry, state, attempt, update])

  useLayoutEffect(() => {
    if (!focusedRetry.current || focusedRetry.current.isConnected) return
    focusedRetry.current = null
    if (document.activeElement === document.body) trigger.current?.focus()
  }, [exclusions, trigger])

  return <section className="state-panel stack compact">
    <h2>{t.excludedCrops}</h2>
    <label className="national-field">{t.searchCrop}<input type="search" value={query}
      onChange={({ target }) => setQuery(target.value)} /></label>
    {exclusions === 'error' ? <>
      <p role="alert">{t.errorBody}</p>
      <button className="button" onClick={() => setAttempt(attempt + 1)}
        onFocus={({ currentTarget }) => { focusedRetry.current = currentTarget }}>{t.retry}</button>
    </> : !exclusions ? <p role="status">{t.loading}</p> : exclusions.length ? <ul role="list">
      {exclusions.filter(({ sourceLabel }) => matchesChoice(query, sourceLabel)).slice(0, 20).map(({ sourceLabel, reason }) =>
        <li key={`${sourceLabel}/${reason}`}><strong>{sourceLabel}</strong>
          <p>{reason.includes('unit') ? t.excludedUnit : t.excludedOther}</p></li>)}
    </ul> : <p>{t.noExcludedCrops}</p>}
  </section>
}
