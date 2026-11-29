// @vitest-environment jsdom
import coverage from '../../../config/coverage.json'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { CropIcon } from './CropIcon'

it('gives every configured crop a distinct 24 px line icon', () => {
  const { crops } = coverage
  const template = document.createElement('template')
  const icon = (id: string) => {
    template.innerHTML = renderToStaticMarkup(<CropIcon cropId={id} />)
    const svg = template.content.querySelector('svg')!
    expect(svg.getAttribute('width')).toBe('24')
    expect(svg.getAttribute('height')).toBe('24')
    expect(svg.getAttribute('stroke-width')).toBe('2')
    expect(svg.getAttribute('stroke-linecap')).toBe('round')
    expect(svg.getAttribute('aria-hidden')).toBe('true')
    return svg.querySelector('path')?.getAttribute('d')
  }
  const fallback = icon('unknown')
  const paths = crops.map(({ id }) => icon(id))
  expect(paths).not.toContain(fallback)
  expect(new Set(paths).size).toBe(crops.length)
})
