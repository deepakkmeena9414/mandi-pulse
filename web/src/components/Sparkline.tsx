import { useEffect, useRef, useState } from 'react'
import type { Manifest, Quote } from '../lib/contracts'
import { chartSegments, exactHistory } from '../lib/history'
import { loadHistory } from '../lib/published'

export default function Sparkline({ manifest, stateId, cropId, quote }: {
  manifest: Manifest; stateId: string; cropId: string; quote: Quote
}) {
  const target = useRef<HTMLSpanElement>(null)
  const [paths, setPaths] = useState<string[]>([])
  useEffect(() => {
    let active = true
    function read() {
      void loadHistory(manifest, stateId, cropId, quote.marketId).then((shard) => {
        if (!active) return
        const days = exactHistory(shard, quote)
        const segments = chartSegments(days)
        const observed = segments.flat().map(({ day }) => day)
        if (new Set(observed.map(({ date }) => date)).size < 3) return
        const prices = observed.map(({ modal }) => modal)
        const min = Math.min(...prices)
        const range = Math.max(...prices) - min
        setPaths(segments.filter((segment) => segment.length > 1).map((segment) =>
          segment.map(({ day, index }, point) => {
            const x = 2 + index * 60 / (days.length - 1)
            const y = range ? 27 - (day.modal - min) * 24 / range : 15
            return `${point === 0 ? 'M' : 'L'}${x.toFixed(2)} ${y.toFixed(2)}`
          }).join(' ')))
      }, () => { /* A missing history shard leaves the row without a sparkline. */ })
    }
    const observer = typeof IntersectionObserver !== 'undefined' && new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting) return
      if (observer) observer.disconnect()
      read()
    })
    if (observer && target.current) observer.observe(target.current)
    else read()
    return () => { active = false; if (observer) observer.disconnect() }
  }, [manifest, stateId, cropId, quote])
  return <span ref={target} className="spark-slot" aria-hidden="true">{paths.length > 0 &&
    <svg className="sparkline" viewBox="0 0 64 30">{paths.map((path) => <path key={path} d={path} pathLength="1" />)}</svg>}
  </span>
}
