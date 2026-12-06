// @vitest-environment jsdom

import { readFileSync } from 'node:fs'
import { URL as FileURL } from 'node:url'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { SeparatedText } from './Sep'

it('gives both middle-dot variants equal visual spacing and preserves spoken word boundaries', () => {
  const css = readFileSync(new FileURL('../vivid.css', import.meta.url), 'utf8')
  const sharedStyle = css.match(/\.sep\s*\{([^}]*)\}/)?.[1]
  expect(sharedStyle).toMatch(/padding-inline:\s*\.[0-9]+em\s*;/)
  expect(sharedStyle).toContain('white-space: pre')
  expect(css.match(/\.sep-mark::before\s*\{([^}]*)\}/)?.[1]?.trim()).toBe('content: " ·";')

  for (const [first, second] of [['Last quote', '5 Dec'], ['आखिरी भाव', '5 दिस']]) {
    for (const literal of [false, true]) {
      const host = document.createElement('div')
      host.innerHTML = renderToStaticMarkup(<SeparatedText text={first + ' · ' + second} literal={literal} />)
      const dot = host.querySelector('.sep [aria-hidden="true"]')
      expect(dot?.textContent).toBe(literal ? '·' : '')
      expect(host.textContent).toBe(first + (literal ? ' · ' : ' ') + second)
      dot?.remove()
      expect(host.textContent?.replace(/ +/g, ' ')).toBe(first + ' ' + second)
    }
  }
})
