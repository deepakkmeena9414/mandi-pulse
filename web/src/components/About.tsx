import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { Messages } from '../i18n/en'
import type { Language, Manifest } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import { loadAboutManifest } from '../lib/published'
import { clearLocalData } from '../lib/reset-local-data'
import { aboutCopy } from './about-copy'
import './About.css'

const issueBase = 'https://github.com/deepakkmeena9414/mandi-pulse/issues/new?template='

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return <a className="about-link" href={href} target="_blank" rel="noopener noreferrer">{children}</a>
}

export function About({ manifest, offline, language, format, t }: {
  manifest?: Manifest; offline: boolean; language: Language; format: Formatters; t: Messages
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  const [publicManifest, setPublicManifest] = useState<Manifest | null>(null)
  const [resetState, setResetState] = useState<'pending' | 'error' | null>(null)
  const copy = aboutCopy[language]
  const release = manifest ?? publicManifest
  const licenceBase = import.meta.env.BASE_URL + 'font-licenses/'

  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [])
  useEffect(() => {
    if (manifest) return
    let active = true
    void loadAboutManifest(offline).then((result) => {
      if (active) setPublicManifest(result)
    })
    return () => { active = false }
  }, [manifest, offline])

  async function reset() {
    if (!navigator.onLine || !window.confirm(copy.confirm)) return
    setResetState('pending')
    try {
      await clearLocalData()
      window.history.replaceState(null, '', import.meta.env.BASE_URL)
      window.location.reload()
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
        <li><ExternalLink href="https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi">{copy.dataset}</ExternalLink></li>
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
      <p>{t.voicePrivacy}</p>
      <p>{copy.hosting}</p>
      <button className="button" onClick={() => void reset()} disabled={offline || resetState === 'pending'}>{copy.clear}</button>
      {offline && <p>{copy.clearOffline}</p>}
      {resetState === 'error' && <p role="alert">{copy.clearError}</p>}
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
    <section className="state-panel">
      <h2>{copy.credits}</h2>
      <p lang="en">Built with OpenAI Codex · GfG × OpenAI Build with Codex Challenge</p>
      <dl>
        <div><dt>{copy.build}</dt><dd><code>{__APP_BUILD__}</code></dd></div>
        <div><dt>{t.releaseId}</dt><dd>{release ? <code>{release.releaseId}</code> : t.unknown}</dd></div>
      </dl>
    </section>
  </article>
}
