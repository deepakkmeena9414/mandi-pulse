import { useEffect, useState } from 'react'
import type { Formatters } from '../lib/format'
import { useReducedMotion } from '../lib/motion'

export function CountUp({ value, format }: { value: number; format: Formatters }) {
  const reduced = useReducedMotion()
  const [progress, setProgress] = useState(0)
  useEffect(() => {
    if (reduced) return
    const start = performance.now() + 300
    let frame = requestAnimationFrame(function advance(now) {
      const fraction = Math.max(0, Math.min(1, (now - start) / 1300))
      setProgress(1 - (1 - fraction) ** 4)
      if (fraction < 1) frame = requestAnimationFrame(advance)
    })
    return () => cancelAnimationFrame(frame)
  }, [reduced])

  const actual = value < 1 ? `<${format.rupees(1)}` : format.rupees(value, 0, true)
  const display = reduced || value < 1 ? actual : format.rupees(Math.max(1, value * progress), 0, true)
  return <><span className="sr-only">{actual}</span><span className="gain-figure" aria-hidden="true">
    {display.startsWith('+') ? <><span className="gain-plus">+</span>{display.slice(1)}</> : display}
  </span></>
}
