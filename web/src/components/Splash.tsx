import { useEffect, useState } from 'react'
import type { Messages } from '../i18n/en'
import { useReducedMotion } from '../lib/motion'
import { Logo } from './Logo'

export function Splash({ loading, t }: { loading: boolean; t: Messages }) {
  const reduced = useReducedMotion()
  const [phase, setPhase] = useState<'waiting' | 'showing' | 'done'>('waiting')

  useEffect(() => {
    if (!loading || reduced || phase === 'done') return
    // Let a validated cache or a fast request satisfy the first render without a flash.
    const delay = phase === 'waiting' ? 140 : 1460
    const timer = window.setTimeout(() => setPhase(phase === 'waiting' ? 'showing' : 'done'), delay)
    return () => window.clearTimeout(timer)
  }, [loading, phase, reduced])

  return loading && !reduced && phase === 'showing' ? (
    <div className="splash" role="status" aria-label={t.loading}>
      <Logo t={t} splash />
      <p>{t.governmentSource}</p>
    </div>
  ) : null
}
