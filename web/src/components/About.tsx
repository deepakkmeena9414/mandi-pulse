import { useRegionManifest } from '../lib/region-manifest'
import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode, RefObject } from 'react'
import type { Messages } from '../i18n/en'
import type { Language, Manifest } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import { reopenFirstView } from '../lib/local-data'
import { loadAboutManifest } from '../lib/published'
import { loadV2Comparison } from '../lib/v2-reader'
import type { V2Selection } from '../lib/published-v2'
import { clearLocalData } from '../lib/reset-local-data'
import { aboutCopy } from './about-copy'
import './About.css'

const issueBase = 'https://github.com/deepakkmeena9414/mandi-pulse/issues/new?template='
const datasetTitle = 'Current Daily Price of Various Commodities from Various Markets (Mandi)'

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return <a className="about-link" href={href} target="_blank" rel="noopener noreferrer">{children}</a>
}

function ClearDataDialog({ copy, cancel, close, confirm, pending, trigger }: {
  copy: typeof aboutCopy.en; cancel: string; close: () => void; confirm: () => void; pending: boolean
  trigger: RefObject<HTMLButtonElement | null>
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const cancelButton = useRef<HTMLButtonElement>(null)
  const title = useId()
  const description = useId()
  useEffect(() => {
    const modal = dialog.current!
    const button = trigger.current
    modal.showModal()
    cancelButton.current?.focus({ preventScroll: true })
    return () => {
      modal.close()
      button?.focus({ preventScroll: true })
    }
  }, [trigger])

  return <dialog ref={dialog} className="clear-data-dialog" aria-labelledby={title} aria-describedby={description}
    aria-busy={pending} onCancel={(event) => { event.preventDefault(); if (!pending) close() }}
    onClick={(event) => {
      if (pending || event.target !== event.currentTarget) return
      const { top, bottom, left, right } = event.currentTarget.getBoundingClientRect()
      if (event.clientY < top || event.clientY > bottom || event.clientX < left || event.clientX > right) close()
    }}>
    <div className="stack compact">
      <h2 id={title}>{copy.clear}</h2>
      <p id={description}>{copy.confirm}</p>
      <div className="actions">
        <button type="button" className="button" ref={cancelButton} onClick={close} disabled={pending}>{cancel}</button>
        <button type="button" className="button clear-data-confirm" onClick={confirm} disabled={pending}>{copy.confirmButton}</button>
      </div>
    </div>
  </dialog>
}

function ImageCredits({ language }: { language: Language }) {
  const manifest = useRegionManifest()
  const hi = language === 'hi'
  return <section className="state-panel image-credits">
    <h2>{hi ? 'चित्रों के श्रेय' : 'Image credits'}</h2>
    <p>{hi ? 'फ़ोटो का आकार बदला गया और उन्हें JPEG में फिर से सहेजा गया। रेखाचित्र मंडी पल्स की मौलिक रचनाएँ हैं।'
      : 'Photos were resized and recompressed as JPEGs. The line art is original to Mandi Pulse.'}</p>
    {manifest && <ul role="list">
      {Object.entries(manifest).map(([id, asset]) => asset.photo && <li key={id}>
        <strong>{asset.title}</strong>
        <p>{asset.credit}{asset.attribution && asset.attribution !== asset.credit ? ` (${asset.attribution})` : ''}</p>
        <ExternalLink href={asset.licence.url}>{asset.licence.name}</ExternalLink>
        {' · '}<ExternalLink href={asset.source}>{hi ? 'कॉमन्स स्रोत' : 'Commons source'}</ExternalLink>
      </li>)}
    </ul>}
  </section>
}

type Provenance = Pick<Manifest, 'releaseId' | 'arrivalDate' | 'fetchedAt'>

export function About({ manifest, offline, language, format, t, national, selection }: {
  manifest?: Provenance; offline: boolean; language: Language; format: Formatters; t: Messages
  national?: boolean; selection?: V2Selection
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const clearButton = useRef<HTMLButtonElement>(null)
  const [publicManifest, setPublicManifest] = useState<Provenance | null>(null)
  const [resetState, setResetState] = useState<'confirm' | 'pending' | 'error' | null>(null)
  const copy = aboutCopy[language]
  const release = manifest ?? publicManifest
  const licenceBase = import.meta.env.BASE_URL + 'font-licenses/'

  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [])
  useEffect(() => {
    if (manifest) return
    let active = true
    const pending = national
      ? loadV2Comparison().then((reader) => reader.loadAboutPointer(offline, selection))
      : loadAboutManifest(offline)
    void pending.then((result) => {
      if (active) setPublicManifest(result)
    }, () => { if (active) setPublicManifest(null) })
    return () => { active = false }
  }, [manifest, offline, national, selection])

  const confirming = resetState === 'confirm' || resetState === 'pending'
  async function reset() {
    setResetState('pending')
    try {
      await clearLocalData()
      reopenFirstView()
    } catch {
      setResetState('error')
    }
  }

  return <article className="about stack">
    <h1 ref={heading} tabIndex={-1}>{t.about}</h1>
    <section className="state-panel">
      <h2>{copy.purpose}</h2>
      <p>{copy.purposeBody}</p>
    </section>
    <section className="state-panel">
      <h2>{copy.prices}</h2>
      <p>{copy.pricesBody}</p>
      <ul>
        <li><ExternalLink href="https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi"><span lang="en">{datasetTitle}</span></ExternalLink></li>
        <li><ExternalLink href="https://www.data.gov.in/Godl">{copy.licence}</ExternalLink></li>
      </ul>
      <dl>
        <div><dt>{copy.releaseDate}</dt><dd>{release ? <time dateTime={release.arrivalDate}>{format.date(release.arrivalDate)}</time> : t.unknown}</dd></div>
        <div><dt>{t.capture}</dt><dd>{release ? <time dateTime={release.fetchedAt}>{format.timestamp(release.fetchedAt)}{'\u00a0IST'}</time> : t.unknown}</dd></div>
        <div><dt>{t.releaseId}</dt><dd>{release ? <code>{release.releaseId}</code> : t.unknown}</dd></div>
      </dl>
    </section>
    <section className="state-panel">
      <h2>{copy.maps}</h2>
      <p>{copy.mapsBody}</p>
      <ul>
        <li><ExternalLink href="https://www.openstreetmap.org/copyright"><span lang="en">© OpenStreetMap contributors · ODbL</span></ExternalLink></li>
        <li><a className="about-link" href={licenceBase + 'anek-devanagari.txt'}>{copy.fontAnek}</a></li>
        <li><a className="about-link" href={licenceBase + 'noto-sans-devanagari.txt'}>{copy.fontNoto}</a></li>
      </ul>
    </section>
    <section className="state-panel">
      <h2>{copy.check}</h2>
      <p>{copy.checkBody}</p>
      <p>{copy.checkCosts}</p>
    </section>
    <section className="state-panel">
      <h2>{copy.privacy}</h2>
      <p>{copy.privacyBody}</p>
      <p>{copy.storage}</p>
      <p>{copy.location}</p>
      <p>{copy.directions}</p>
      <p>{t.voicePrivacy}</p>
      <p>{copy.hosting}</p>
      <button className="button" ref={clearButton} aria-haspopup="dialog" onClick={() => setResetState('confirm')}>{copy.clear}</button>
      {resetState === 'error' && <p role="alert">{copy.clearError}</p>}
      {confirming && <ClearDataDialog copy={copy} cancel={t.cancel} close={() => setResetState(null)}
        confirm={() => void reset()} pending={resetState === 'pending'} trigger={clearButton} />}
    </section>
    <section className="state-panel">
      <h2>{copy.official}</h2>
      <p>{copy.officialBody}</p>
    </section>
    <section className="state-panel">
      <h2>{copy.feedback}</h2>
      <p>{copy.issuePrivacy}</p>
      <ul>
        <li><ExternalLink href={issueBase + 'wrong-price-or-location.yml'}>{copy.priceIssue}</ExternalLink></li>
        <li><ExternalLink href={issueBase + 'translation.yml'}>{copy.translationIssue}</ExternalLink></li>
        <li><ExternalLink href={issueBase + 'bug.yml'}>{copy.bugIssue}</ExternalLink></li>
      </ul>
    </section>
    {__REGION_ART__ && <ImageCredits language={language} />}
    <section className="state-panel">
      <h2>{copy.credits}</h2>
      <p lang="en">Built with OpenAI Codex · GfG × OpenAI Build with Codex Challenge</p>
      <dl>
        <div><dt>{copy.build}</dt><dd><code>{__APP_BUILD__}</code></dd></div>
      </dl>
    </section>
  </article>
}
