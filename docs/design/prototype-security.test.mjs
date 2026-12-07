import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { Script } from 'node:vm'

for (const version of [7, 8, 9, 10]) {
  test(`v${version} inline script uses DOM updates and explicit dispatch`, () => {
    const file = `./v${version}/prototype.html`
    const html = readFileSync(new URL(file, import.meta.url), 'utf8')
    const scripts = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)]
    assert(scripts.length > 0, `Missing inline script in ${file}`)
    for (const [, source] of scripts) {
      new Script(source, { filename: file })
      // These prototypes do not need innerHTML, even for literal markup.
      assert.doesNotMatch(source, /\binnerHTML\b/, 'Use DOM updates instead of assigning HTML')
      assert.doesNotMatch(source, /\]\s*(?:\?\.\s*)?\(/, 'Look up allowed handlers explicitly before calling')
    }
  })
}
