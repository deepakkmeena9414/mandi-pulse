import { useId } from 'react'
import type { HistoryDay } from '../lib/contracts'
import type { Formatters } from '../lib/format'
import { chartSegments } from '../lib/history'
import type { Messages } from '../i18n/en'

export default function HistoryChart({ days, format, t }: { days: readonly HistoryDay[]; format: Formatters; t: Messages }) {
  const pattern = useId()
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
  return (
    <figure className="history-chart">
      <div className="chart-axis meta" aria-hidden="true"><span>{format.rupees(axisMax)}</span><span>{format.rupees(axisMin)}</span></div>
      <svg viewBox="0 0 320 110" aria-hidden="true">
        <defs>
          <pattern id={pattern} width="4" height="4" patternUnits="userSpaceOnUse">
            <path className="chart-hatch" d="M0 4L4 0" />
          </pattern>
        </defs>
        <path className="chart-grid" d="M10 7V103H310" />
        {segments.map((segment) => {
          const first = segment[0]!
          const area = [...segment.map(({ index, day }) => `${x(index)},${y(day.max)}`),
            ...[...segment].reverse().map(({ index, day }) => `${x(index)},${y(day.min)}`)].join(' ')
          return <g key={first.index}>
            {segment.length === 1 ? <>
              <line className="chart-range" x1={x(first.index)} x2={x(first.index)} y1={y(first.day.min)} y2={y(first.day.max)} />
              <circle className="chart-point" cx={x(first.index)} cy={y(first.day.modal)} r="3.5" />
            </> : <>
              <polygon fill={`url(#${pattern})`} points={area} />
              <polyline className="chart-modal" points={segment.map(({ index, day }) => `${x(index)},${y(day.modal)}`).join(' ')} />
            </>}
          </g>
        })}
      </svg>
      <div className="chart-labels meta" aria-hidden="true"><span>{format.shortDate(days[0]!.date)}</span><span>{format.shortDate(days.at(-1)!.date)}</span></div>
      <figcaption className="chart-labels meta"><span><i className="legend-range" />{t.priceRange}{t.unitQ}</span><span><i className="legend-modal" />{t.modal}{t.unitQ}</span></figcaption>
    </figure>
  )
}
