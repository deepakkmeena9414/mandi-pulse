import { useId } from 'react'
import type { HistoryDay } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import { chartSegments } from '../lib/history'
import type { Messages } from '../i18n/en'

export default function HistoryChart({ days, format, t }: { days: readonly HistoryDay[]; format: Formatters; t: Messages }) {
  const gradient = useId()
  const segments = chartSegments(days)
  const points = segments.flat()
  if (!points.length) return null
  const lowest = Math.min(...points.map(({ day }) => day.min))
  const highest = Math.max(...points.map(({ day }) => day.max))
  const padding = Math.max((highest - lowest) * .1, 1)
  const axisMin = lowest - padding
  const axisMax = highest + padding
  const x = (index: number) => 10 + index * 300 / Math.max(1, days.length - 1)
  const y = (value: number) => 103 - 96 * (value - axisMin) / (axisMax - axisMin)
  const missing = days.reduce<number[]>((gaps, day, index) => {
    if (day.modal === null && index > 0 && days[index - 1]?.modal !== null) gaps.push(index)
    return gaps
  }, [])
  const start = missing[0]
  const afterGap = missing.length === 1 && start !== undefined && points[0]!.index < start
    ? points.find(({ index }) => index > start) : undefined
  const gapX = afterGap && start !== undefined ? (x(start) + x(afterGap.index - 1)) / 2 : undefined
  return (
    <figure className="history-chart">
      <div className="chart-axis meta" aria-hidden="true"><span>{format.rupees(axisMax)}</span><span>{format.rupees(axisMin)}</span></div>
      <svg viewBox="0 0 320 110" aria-hidden="true">
        <defs>
          <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--g)" stopOpacity=".34" />
            <stop offset="100%" stopColor="var(--g)" stopOpacity=".04" />
          </linearGradient>
        </defs>
        <path className="chart-grid" d="M10 7H310M10 39H310M10 71H310M10 103H310" />
        {segments.map((segment) => {
          const first = segment[0]!
          const area = [...segment.map(({ index, day }) => `${x(index)},${y(day.max)}`),
            ...[...segment].reverse().map(({ index, day }) => `${x(index)},${y(day.min)}`)].join(' ')
          return <g key={first.index}>
            {segment.length === 1 ? <>
              <line className="chart-range" x1={x(first.index)} x2={x(first.index)} y1={y(first.day.min)} y2={y(first.day.max)} />
              <circle className="chart-point" cx={x(first.index)} cy={y(first.day.modal)} r="3.5" />
            </> : <>
              <polygon fill={`url(#${gradient})`} points={area} />
              <polyline className="chart-modal" pathLength="1" points={segment.map(({ index, day }) => `${x(index)},${y(day.modal)}`).join(' ')} />
            </>}
          </g>
        })}
        {gapX !== undefined && <g className="chart-gap">
          <rect x={gapX - 26} y="43" width="52" height="33" rx="8" />
          <text x={gapX} y="64" textAnchor="middle">{t.noQuoteDay}</text>
        </g>}
      </svg>
      <div className="chart-labels meta" aria-hidden="true"><span>{format.shortDate(days[0]!.date)}</span><span>{format.shortDate(days.at(-1)!.date)}</span></div>
      <figcaption className="chart-labels meta"><span><i className="legend-range" />{t.priceRange}{t.unitQ}</span><span><i className="legend-modal" />{t.modal}{t.unitQ}</span></figcaption>
    </figure>
  )
}
