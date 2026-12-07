import { createHash } from 'node:crypto'
import { mkdtemp, readFile, realpath, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import type { OutputAsset, RollupOutput } from 'rollup'
import { build } from 'vite'
import { expect, it, vi } from 'vitest'
import { contentSecurityPolicy } from './csp'

function asset(result: RollupOutput | RollupOutput[], name: string) {
  const outputs = Array.isArray(result) ? result.flatMap(({ output }) => output) : result.output
  const file = outputs.find((entry): entry is OutputAsset => entry.type === 'asset' && entry.fileName === name)
  expect(typeof file?.source).toBe('string')
  return file!.source as string
}

function scriptHash(html: string) {
  const metas = html.match(/<meta\b[^>]*\bhttp-equiv\s*=\s*["']?content-security-policy\b[^>]*>/gi) ?? []
  expect(metas).toHaveLength(1)
  const policy = /\bcontent="([^"]+)"/.exec(metas[0]!)![1]!
  const script = /<script id="startup-preferences">([\s\S]+?)<\/script>/.exec(html)![1]!
  const hash = createHash('sha256').update(script.replace(/\r\n?/g, '\n')).digest('base64')
  expect(policy.split('; ').find((directive) => directive.startsWith('script-src ')))
    .toBe(`script-src 'self' 'sha256-${hash}'`)
  expect(html.indexOf(metas[0]!)).toBeLessThan(html.indexOf('<script'))
  return hash
}

it('hashes the emitted script and changes the hash when the script changes', async () => {
  const root = await mkdtemp(join(await realpath(tmpdir()), 'mandi-csp-'))
  try {
    const hashes = []
    for (const value of ['first', 'second']) {
      await writeFile(join(root, 'index.html'), `<!doctype html><html><head><script id="startup-preferences">\r\nwindow.example = '${value}'\r\n</script></head><body></body></html>`)
      const result = await build({ root, configFile: false, plugins: [contentSecurityPolicy()], build: { write: false }, logLevel: 'silent' })
      hashes.push(scriptHash(asset(result as RollupOutput, 'index.html')))
    }
    expect(hashes[0]).not.toBe(hashes[1])
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})

it('protects the real production HTML and precaches the lazy About route', async () => {
  const revision = 'a1b2c3d' + '0'.repeat(33)
  vi.stubEnv('GITHUB_SHA', revision)
  const outDir = await mkdtemp(join(await realpath(tmpdir()), 'mandi-shell-'))
  let result: RollupOutput
  try {
    result = await build({ build: { outDir }, logLevel: 'silent' }) as RollupOutput
    const worker = await readFile(join(outDir, 'sw.js'), 'utf8')
    const paths = JSON.parse(/^const shell = (\[.*\])$/m.exec(worker)![1]!) as string[]
    const digests = /^const digests = (\[.*\])$/m.exec(worker)
    expect(digests, 'worker embeds the SHA-256 digests of the shell').not.toBeNull()
    const expected = await Promise.all(paths.map(async (path) =>
      createHash('sha256').update(await readFile(join(outDir, path))).digest('hex')))
    expect(JSON.parse(digests![1]!)).toEqual(expected)
    expect(paths).toContain('index.html')
    expect(paths).toContain('manifest.webmanifest')
    const html = await readFile(join(outDir, 'index.html'), 'utf8')
    scriptHash(html)
    const favicon = /<link rel="icon" href="data:image\/svg\+xml,([^"]+)"/.exec(html)?.[1]
    expect(favicon).toBeDefined()
    expect(decodeURIComponent(favicon!)).toBe((await readFile(join(outDir, 'favicon.svg'), 'utf8')).trim())
    expect(html).toContain(`<img src="data:image/svg+xml,${favicon}"`)
    expect(paths).not.toContain('favicon.svg')
  } finally {
    vi.unstubAllEnvs()
    await rm(outDir, { recursive: true, force: true })
  }
  const html = asset(result, 'index.html')
  scriptHash(html)
  expect(html.match(/<script(?![^>]*\bsrc=)[^>]*>/g)).toEqual(['<script id="startup-preferences">'])
  expect(html).toContain('<meta name="referrer" content="no-referrer"')
  const about = result.output.find(({ fileName }) => /^assets\/About-.+\.js$/.test(fileName))
  if (about?.type !== 'chunk') throw new Error('Expected a lazy About chunk')
  expect(about.code).toContain(revision.slice(0, 7))
  expect(about.code).not.toContain(revision)
  expect(html).not.toContain(about.fileName)
  const national = result.output.find(({ fileName }) => /^assets\/published-v2-.+\.js$/.test(fileName))
  if (national?.type !== 'chunk') throw new Error('Expected the lazy national reader')
  expect(html).not.toContain(national.fileName)
  const serviceWorker = asset(result, 'sw.js')
  expect(serviceWorker).toContain(JSON.stringify(about.fileName))
  const precache = JSON.parse(serviceWorker.match(/^const shell = (\[.*\])$/m)![1]!) as string[]
  expect(precache.some((path) => /(?:^|\/)(?:data|gross|geography|history|regions)\//.test(path))).toBe(false)
  expect(precache).toContain('apple-touch-icon.png')
  const scenes = JSON.parse(/^const art = (\[.*\])$/m.exec(serviceWorker)![1]!) as string[]
  expect(scenes.filter((file) => file.endsWith('.svg'))).toHaveLength(4)
  expect(scenes).toContainEqual(expect.stringMatching(/^assets\/Scene-.+\.js$/))
  const regionalChunks = result.output.filter(({ fileName }) => /^assets\/(?:RegionArt|region-manifest)-.+\.js$/.test(fileName))
  expect(regionalChunks.map(({ fileName }) => fileName)).toEqual(expect.arrayContaining([expect.stringMatching(/^assets\/RegionArt-.+\.js$/)]))
  for (const { fileName } of regionalChunks) expect(scenes).toContain(fileName)
  expect(about.imports.some((path) => scenes.includes(path))).toBe(false)
  for (const scene of scenes) {
    expect(result.output.some(({ fileName }) => fileName === scene)).toBe(true)
    expect(precache).not.toContain(scene)
    expect(html).not.toContain(scene)
  }
}, 20_000)
