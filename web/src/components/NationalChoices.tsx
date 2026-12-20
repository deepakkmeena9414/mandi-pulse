import { useId, useLayoutEffect, useRef, useState } from 'react'
import { Search } from 'lucide-react'
import { fill } from '../i18n/fill'
import type { ComparisonMessages as Messages } from '../i18n/en-comparison'
import type { Formatters } from '../lib/format'
import type { Language, Names } from '../lib/contracts'

export function matchesChoice(query: string, ...labels: string[]) {
  const normalized = query.trim().normalize().toLowerCase()
  return labels.some((label) => label.normalize().toLowerCase().includes(normalized))
}

export function popularCrops<T extends { id: string; reportingMarkets: number }>(crops: readonly T[], local: ReadonlySet<string>) {
  return [...crops].sort((a, b) => Number(local.has(b.id)) - Number(local.has(a.id)) ||
    b.reportingMarkets - a.reportingMarkets || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
}

export type Choice = { id: string; names: Names; aliases?: readonly string[]; category?: string; note?: string }

export function NationalChoices({ choices, language, searchLabel, t, format, choose, categories = false, limit = 20, releaseId }: {
  choices: readonly Choice[]
  language: Language
  searchLabel: string
  t: Messages
  format: Formatters
  choose: (id: string) => void
  categories?: boolean
  limit?: number
  releaseId?: string
}) {
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [page, setPage] = useState({ releaseId, visible: limit })
  const visible = page.releaseId === releaseId ? page.visible : limit
  const setVisible = (visible: number) => setPage({ releaseId, visible })
  if (page.releaseId !== releaseId) setVisible(limit)
  const categoryId = useId()
  const list = useRef<HTMLUListElement>(null)
  const search = useRef<HTMLInputElement>(null)
  const focusedOption = useRef<HTMLElement>(null)
  const nextFocus = useRef<number | undefined>(undefined)
  useLayoutEffect(() => {
    if (!focusedOption.current || focusedOption.current.isConnected) return
    focusedOption.current = null
    if (nextFocus.current === undefined && document.activeElement === document.body) search.current?.focus()
  })
  useLayoutEffect(() => {
    if (nextFocus.current === undefined) return
    list.current?.querySelectorAll('button')[nextFocus.current]?.focus()
    nextFocus.current = undefined
  }, [visible])
  const allCategories = [...new Set(choices.flatMap(({ category }) => category ? [category] : []))].sort()
  if (category && !allCategories.includes(category)) setCategory('')
  const labels: Record<string, string> = {
    cereal: t.categoryCereal, grain: t.categoryCereal, pulse: t.categoryPulse, oilseed: t.categoryOilseed,
    vegetable: t.categoryVegetable, fruit: t.categoryFruit, spice: t.categorySpice,
  }
  const results = choices.filter((item) => (!category || category === item.category) &&
    matchesChoice(query, item.names.en, item.names.hi, ...(item.aliases ?? [])))
  return <div className="stack compact">
    <div className="search-row">
      <label className="search-box">
        <Search size={18} aria-hidden="true" />
        <span className="sr-only">{searchLabel}</span>
        <input ref={search} type="search" value={query} placeholder={searchLabel} onChange={({ target }) => {
          setQuery(target.value)
          setVisible(limit)
        }} />
      </label>
      {query && <button className="button" onClick={() => { setQuery(''); setVisible(limit) }}>{t.clear}</button>}
    </div>
    {categories && allCategories.length > 0 && <label className="national-field" htmlFor={categoryId}>
      <span>{t.cropCategory}</span>
      <select id={categoryId} value={category} onFocus={({ currentTarget }) => { focusedOption.current = currentTarget }}
        onChange={({ target }) => {
          setCategory(target.value)
          setVisible(limit)
        }}>
        <option value="">{t.allCategories}</option>
        {allCategories.map((value) => <option key={value} value={value}>{labels[value] ?? t.categoryOther}</option>)}
      </select>
    </label>}
    <p className="meta" role="status">{fill(t.pickerCount, {
      shown: format.number(Math.min(visible, results.length)), total: format.number(results.length),
    })}</p>
    {results.length ? <ul ref={list} className="national-options" role="list" onFocus={({ target }) => { focusedOption.current = target }}>
      {results.slice(0, visible).map(({ id, names, note }) => <li key={id}>
        <button className="button" onClick={() => choose(id)}>
          <span>{names[language]}</span>
          {note && <small>{note}</small>}
        </button>
      </li>)}
    </ul> : <p>{t.noMatches}</p>}
    {results.length > visible && <button className="button" onFocus={({ currentTarget }) => { focusedOption.current = currentTarget }}
      onClick={(event) => {
        if (event.detail === 0) nextFocus.current = visible
        setVisible(visible + limit)
      }}>{t.showMore}</button>}
  </div>
}
