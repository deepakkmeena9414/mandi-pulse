import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { expect, it } from 'vitest'

const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8')
const startup = /<script id="startup-preferences">([\s\S]*?)<\/script>/.exec(html)![1]!

it.each([
  [null, false, 'light', 'hi-IN'],
  [null, true, 'light', 'hi-IN'],
  [{ theme: 'system' }, true, 'light', 'hi-IN'],
  [{ theme: 'dark', language: 'hi' }, false, 'dark', 'hi-IN'],
  [{ theme: 'light' }, true, 'light', 'hi-IN'],
  [{ theme: 'system', matchPhoneTheme: true, language: 'en' }, true, 'dark', 'en-IN'],
  [{ theme: 'system', matchPhoneTheme: true }, false, 'light', 'hi-IN'],
] as const)('applies saved preferences before app startup for %j and dark phone=%s', (settings, matches, theme, lang) => {
  const root = { dataset: {}, lang: 'en-IN' }
  const meta = { content: '' }
  runInNewContext(startup.replace('%MODE%', 'national'), {
    document: { documentElement: root, querySelector: () => meta },
    localStorage: { getItem: () => JSON.stringify(settings) },
    matchMedia: () => ({ matches }),
  })
  expect(root.dataset).toMatchObject({ theme })
  expect(root.lang).toBe(lang)
  expect(meta.content).toBe(theme === 'dark' ? '#211914' : '#FCF8EE')
})
