import { Component, Suspense } from 'react'
import type { ReactNode } from 'react'
import type { WelcomeMessages as Messages } from '../i18n/welcome'
import { DetailSheet } from './DetailSheet'

export class PanelBoundary extends Component<{
  children: ReactNode; fallback: ReactNode; onError?: () => void
}> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch() {
    this.props.onError?.()
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}

function focusFailureHeading(heading: HTMLHeadingElement | null) {
  heading?.focus({ preventScroll: true })
}

export function LazyPanel({ children, t, back, retry, onError, sheet, reopen, loading = t.loading }: {
  children: ReactNode; t: Messages; back: () => void; retry?: () => void; onError?: () => void
  sheet?: boolean; reopen?: boolean; loading?: string
}) {
  const actions = <>
    <p>{reopen ? t.sheetRetryHelp : t.screenRetryHelp}</p>
    <div className="actions">
      <button className="button primary" onClick={retry ?? (() => window.location.reload())}>{t.reloadToRetry}</button>
      <button className="button" onClick={back}>{t.backToSaved}</button>
    </div>
  </>
  // A rejected ES module can stay cached in this document, even after React remounts.
  const fallback = sheet ? <DetailSheet title={t.screenError} onClose={back} t={t}>{actions}</DetailSheet>
    : <section className="state-panel" role="alert"><h1 ref={focusFailureHeading} tabIndex={-1}>{t.screenError}</h1>{actions}</section>
  return <PanelBoundary fallback={fallback} onError={onError}>
    <Suspense fallback={<p role="status">{loading}</p>}>{children}</Suspense>
  </PanelBoundary>
}
