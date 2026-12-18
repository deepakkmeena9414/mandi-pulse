import assert from 'node:assert/strict'
import { Buffer } from 'node:buffer'
import console from 'node:console'
import { performance } from 'node:perf_hooks'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs'
import { createServer } from 'node:http'
import { tmpdir } from 'node:os'
import { dirname, join, relative, resolve } from 'node:path'
import process from 'node:process'
import { fileURLToPath, URL } from 'node:url'
import { parseArgs } from 'node:util'
import { gzipSync } from 'node:zlib'
import { decode } from '@jridgewell/sourcemap-codec'
import { chromium, errors as playwrightErrors } from 'playwright-core'
import { build } from 'vite'

const web = fileURLToPath(new URL('..', import.meta.url))
const base = '/mandi-pulse/'
const launchArgs = ['--single-process', '--disable-gpu', '--disable-software-rasterizer', '--use-gl=disabled']
const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: {
    'build-dir': { type: 'string' },
    'audit-dir': { type: 'string' },
    matrix: { type: 'boolean' },
    throttle: { type: 'boolean' },
    record: { type: 'boolean' },
    'single-process': { type: 'boolean' },
    verify: { type: 'boolean' },
  },
})
assert(positionals.length <= 1, 'Usage: node measure-national-shell.mjs [staged-site-or-v2-dir]')
const work = mkdtempSync(join(tmpdir(), 'mandi-shell-budget-'))
const gzipBytes = (raw) => gzipSync(raw, { level: 6 }).length
const json = (root, path) => JSON.parse(readFileSync(join(root, path), 'utf8'))
const table = (columns, rows) => [
  `| ${columns.join(' | ')} |`,
  `| ${columns.map(() => '---').join(' | ')} |`,
  ...rows.map((row) => `| ${row.join(' | ')} |`),
].join('\n')

function comparisonJourneys(data) {
  const pointer = json(data, 'latest.json')
  const revision = resolve(data, pointer.basePath.replace(/^data\/v2\//, ''))
  const states = json(revision, 'catalogue.json').states
  const dataBytes = (root, path) => gzipBytes(readFileSync(join(root, path)))
  const fixedBytes = dataBytes(data, 'latest.json') + dataBytes(data, 'health.json') + dataBytes(revision, 'catalogue.json')
  const stateBytes = new Map()
  const quoteBytes = new Map()
  function memoBytes(cache, path) {
    if (!cache.has(path)) cache.set(path, dataBytes(revision, path))
    return cache.get(path)
  }
  const journeys = []
  for (const file of readdirSync(join(revision, 'districts')).sort()) {
    const path = `districts/${file}`
    const district = json(revision, path)
    const stateId = district.stateId
    const entryBytes = fixedBytes + dataBytes(revision, path) + memoBytes(stateBytes, `states/${stateId}.json`)
    for (const { cropId, fresh, carried } of district.availability) {
      if (!fresh && !carried) continue
      journeys.push({ stateId, districtId: district.districtId, cropId,
        bytes: entryBytes + memoBytes(quoteBytes, `quotes/${stateId}/${cropId}.json`) })
    }
  }
  assert(journeys.length, 'No reported comparison in this v2 revision')
  const largest = journeys.reduce((a, b) => a.bytes >= b.bytes ? a : b)
  const typical = journeys.find(({ districtId, cropId }) => districtId === 'mp-ujjain' && cropId === 'soybean')
  function labels({ stateId, districtId, cropId, bytes }) {
    const state = json(revision, `states/${stateId}.json`)
    const district = state.packing
      ? state.districts.find(([id]) => id === districtId)
      : state.districts.find(({ id }) => id === districtId)?.names
    const crop = state.packing
      ? state.crops.find(([id]) => id === cropId)
      : state.crops.find(({ id }) => id === cropId)?.names
    const names = (value) => Array.isArray(value) ? { en: value[1], hi: value[2] ?? value[1] } : value
    return { stateId, districtId, cropId, bytes, arrivalDate: pointer.arrivalDate,
      labels: [states.find(({ id }) => id === stateId).names, names(district), names(crop)] }
  }
  return [...(typical && typical !== largest ? [labels(typical)] : []), labels(largest)]
}

const contentTypes = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css',
  '.json': 'application/json', '.webmanifest': 'application/manifest+json',
  '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.png': 'image/png', '.jpg': 'image/jpeg' }

function startServer(dist, data, workerScripts) {
  const compressed = new Map()
  const server = createServer((request, response) => {
    const url = new URL(request.url, 'http://localhost')
    if (url.pathname.startsWith(base)) {
      const name = url.pathname.slice(base.length) || 'index.html'
      if (name === 'sw.js') workerScripts.push(performance.timeOrigin + performance.now())
      const root = name.startsWith('data/v2/') ? data : dist
      const path = resolve(root, root === data ? name.slice('data/v2/'.length) : name)
      if (relative(root, path).startsWith('..')) return response.writeHead(404).end()
      try {
        const body = readFileSync(path)
        const extension = path.slice(path.lastIndexOf('.'))
        const headers = { 'Content-Type': contentTypes[extension] ?? 'application/octet-stream' }
        if (values.throttle && contentTypes[extension] && !['.woff2', '.png', '.jpg'].includes(extension) &&
            request.headers['accept-encoding']?.includes('gzip')) {
          if (!compressed.has(path)) compressed.set(path, gzipSync(body, { level: 6 }))
          response.writeHead(200, { ...headers, 'Content-Encoding': 'gzip', Vary: 'Accept-Encoding' }).end(compressed.get(path))
          return
        }
        response.writeHead(200, headers).end(body)
        return
      } catch (error) {
        if (error.code !== 'ENOENT') return response.writeHead(500).end()
      }
    }
    response.writeHead(404).end()
  })
  return new Promise((done) => server.listen(0, '127.0.0.1', () => done(server)))
}

async function pickComparison(page, origin, journey, language, verifyFocus = false) {
  const hindi = language === 'hi'
  const [state, district, crop] = journey.labels.map((names) => names[language])
  const button = (name) => page.getByRole('button', { name, exact: typeof name === 'string' })
  await page.goto(origin + base, { waitUntil: 'commit' })
  const chooseLanguage = button(hindi ? 'हिन्दी Hindi' : 'English English')
  await chooseLanguage.waitFor()
  // Exercise deferred Welcome work before leaving it, even with fast click automation.
  await page.waitForLoadState('networkidle')
  await chooseLanguage.click()
  await button(hindi ? 'आगे बढ़ें' : 'Continue').click()
  const stateHeading = page.getByRole('heading', { name: hindi ? 'अपना राज्य या केंद्र शासित प्रदेश चुनें' : 'Choose your state or UT' })
  await stateHeading.waitFor()
  if (verifyFocus) {
    await page.waitForFunction(() => globalThis.document.activeElement === globalThis.document.querySelector('main h1'))
    await page.keyboard.press('Tab')
    assert.equal(await page.evaluate("document.activeElement.tagName"), 'BUTTON')
  }
  await button(state).click()
  await page.getByRole('searchbox', { name: hindi ? 'ज़िला खोजें' : 'Search districts' }).fill(district)
  await button(district).click()
  await page.getByRole('searchbox', { name: hindi ? 'फसल खोजें' : 'Search crops' }).fill(crop)
  const choice = button(new RegExp(`^${crop.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s`))
  await choice.evaluate((element) => {
    element.addEventListener('click', () => globalThis.performance.mark('audit-selection'), { once: true })
  })
  await choice.click()
}

const regionalPath = (path) => path.startsWith('regions/') ||
  /^assets\/(?:RegionArt|ImageCredits|region-manifest)-[^/]+\.js$/.test(path) ||
  /^assets\/RegionArt-[^/]+\.css$/.test(path)

async function waitForRegionRequests(page, origin, region, requests) {
  if (!region) return
  const waitFor = async (paths) => {
    const urls = new Set(paths.filter(Boolean).map((path) => origin + base + path))
    const matches = (request) => urls.has(request.url())
    if (!urls.size || requests.some(({ request }) => matches(request))) return
    try {
      await page.waitForRequest(matches, { timeout: 5_000 })
    } catch (error) {
      if (!(error instanceof playwrightErrors.TimeoutError)) throw error
    }
  }
  // Single-size baseline shells can show just the drawing. Current shells can
  // request both layers, with the photo omitted on constrained connections.
  const photos = [region.photo, region.photoSmall?.path]
  if (region.photoSmall) await Promise.all([waitFor([region.art]), waitFor(photos)])
  else await waitFor([region.art, region.photo])
}

async function measure(browser, origin, workerScripts, precache, journey, language, theme, width, entry, worker, region) {
  const context = await browser.newContext({ viewport: { width, height: 810 }, isMobile: true,
    hasTouch: true, colorScheme: theme, reducedMotion: 'reduce', serviceWorkers: worker ? 'allow' : 'block',
    timezoneId: 'Asia/Kolkata' })
  try {
    await context.route('**/*', (route) => route.request().url().startsWith(origin + base) ? route.continue() : route.abort())
    const { stateId, districtId, cropId } = journey
    const saved = entry === 'saved' ? {
      language, theme, textScale: 100, alertWhenPays: true, nationalLanguageChosen: true,
      stateId, districtId, cropId, lot: null,
      trip: { vehicleId: 'tractor', loadQuintals: 20, minimumGainPerTrip: 1000, rates: {}, overridesByDistrict: {} },
    } : null
    const initialSettings = saved ?? (theme === 'dark' ? { theme } : null)
    const fixedTime = Date.parse(`${journey.arrivalDate}T15:30:00+05:30`)
    await context.addInitScript(({ settings, fixedTime, origin }) => {
      if (globalThis.location.origin !== origin || globalThis.top !== globalThis) return
      const { Date, document, MutationObserver, performance } = globalThis
      // Freeze quote freshness without replacing the browser's paint and navigation clock.
      globalThis.Date = new Proxy(Date, {
        apply: () => new Date(fixedTime).toString(),
        construct: (target, args, newTarget) => Reflect.construct(target, args.length ? args : [fixedTime], newTarget),
        get: (target, key, receiver) => key === 'now' ? () => fixedTime : Reflect.get(target, key, receiver),
      })
      // Init scripts run on every new document. Preserve choices made during this visit.
      if (settings && !globalThis.localStorage.getItem('mandi-pulse.settings.v1')) {
        globalThis.localStorage.setItem('mandi-pulse.settings.v1', JSON.stringify(settings))
      }
      let welcome
      const observer = new MutationObserver(() => {
        const sample = document.querySelector('.welcome-sample')
        if (!welcome && sample?.getClientRects().length) {
          welcome = sample
          globalThis.requestAnimationFrame(() => globalThis.requestAnimationFrame(() => {
            if (sample.isConnected) performance.mark('audit-welcome-paint')
          }))
        } else if (welcome && !welcome.isConnected && !performance.getEntriesByName('audit-welcome-end').length) {
          performance.mark('audit-welcome-end')
        }
        const comparison = document.querySelector('.today .hero, .today .state-panel')
        if (!comparison || !comparison.getClientRects().length) return
        observer.disconnect()
        globalThis.requestAnimationFrame(() => globalThis.requestAnimationFrame(() => performance.mark('audit-comparison-paint')))
      })
      observer.observe(document, { attributes: true, childList: true, subtree: true })
    }, { settings: initialSettings, fixedTime, origin })
    const page = await context.newPage()
    page.setDefaultTimeout(20_000)
    const regional = (url) => url.startsWith(origin + base) && regionalPath(url.slice((origin + base).length))
    const optional = (url) => regional(url) || /\/(?:road-to-mandi|grain-in-hands|mandi-yard|crop-growing)-[^/]+\.svg$/.test(url)
      || /\/assets\/Scene-[^/]+\.js$/.test(url)
    const cdp = await context.newCDPSession(page)
    const browserStarts = new Map()
    let browserEpoch
    cdp.on('Network.requestWillBeSent', ({ request, timestamp, wallTime }) => {
      if (!request.url.startsWith(origin + base) || !Number.isFinite(timestamp)) return
      // The paired wall time aligns Chromium's monotonic clock with performance.timeOrigin.
      if (Number.isFinite(wallTime)) browserEpoch ??= (wallTime - timestamp) * 1_000
      if (browserEpoch === undefined || !optional(request.url)) return
      const key = `${request.method} ${request.url}`
      if (!browserStarts.has(key)) browserStarts.set(key, [])
      browserStarts.get(key).push(browserEpoch + timestamp * 1_000)
    })
    await cdp.send('Network.enable')
    if (values.throttle) {
      await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 })
      await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 400,
        downloadThroughput: 50_000, uploadThroughput: 50_000, connectionType: 'cellular3g' })
    }
    const requests = []
    const installationRequests = []
    const errors = []
    const navigations = []
    page.on('framenavigated', (frame) => {
      if (frame !== page.mainFrame() || !frame.url().startsWith(origin + base)) return
      const { pathname, hash } = new URL(frame.url())
      navigations.push(pathname + hash)
    })
    const scriptCount = workerScripts.length
    page.on('pageerror', (error) => errors.push(error.message))
    page.on('request', (request) => {
      const started = performance.timeOrigin + performance.now()
      const url = request.url()
      if (url.startsWith(origin + base) && url !== origin + base + 'sw.js') {
        requests.push({ request, started, isOptional: optional(url) })
      }
    })
    context.on('response', (response) => {
      if (response.request().serviceWorker() && response.url() !== origin + base + 'sw.js') {
        if (!optional(response.url())) installationRequests.push(response)
      }
    })
    let paint
    try {
      if (saved) await page.goto(origin + base, { waitUntil: 'commit' })
      else await pickComparison(page, origin, journey, language)
      await page.waitForFunction(() => globalThis.performance.getEntriesByName('audit-comparison-paint').length)
      paint = await page.evaluate((entry) => {
        const { performance } = globalThis
        return {
          origin: performance.timeOrigin,
          painted: performance.getEntriesByName('audit-comparison-paint')[0].startTime,
          welcomePainted: performance.getEntriesByName('audit-welcome-paint')[0]?.startTime,
          welcomeEnded: performance.getEntriesByName('audit-welcome-end')[0]?.startTime,
          started: entry === 'saved' ? 0 : performance.getEntriesByName('audit-selection')[0].startTime,
        }
      }, entry)
    } catch (error) {
      const screen = await page.locator('main').innerText({ timeout: 500 }).catch(() => '')
      throw new Error(`${entry} ${districtId}/${cropId} ${language} ${theme} ${width} worker=${worker}: ${errors.join(', ') || screen.slice(0, 400)}. Main-frame routes: ${navigations.join(' → ')}`, { cause: error })
    }
    await page.evaluate('document.fonts.ready.then(() => undefined)')
    let workerDelay
    if (worker) {
      await page.waitForFunction(() => globalThis.navigator.serviceWorker.controller)
      assert.equal(workerScripts.length - scriptCount, 1, 'Expected one cold worker script request')
      // The worker script must reach the server before its install handler can request any precache assets.
      workerDelay = workerScripts[scriptCount] - (paint.origin + paint.painted)
      if (!values.record) assert(workerDelay >= 0,
        `${entry} ${districtId}/${cropId} ${language} ${theme} ${width}: worker script reached server ${(-workerDelay).toFixed(1)} ms before useful paint marker`)
      assert.deepEqual(installationRequests.map((response) => {
        assert(response.ok(), `Precache failed: ${new URL(response.url()).pathname}`)
        return new URL(response.url()).pathname.slice(base.length)
      }).sort(), [...precache].sort(), 'Cold worker must fetch the full precache')
    } else {
      assert.equal(workerScripts.length, scriptCount, 'Worker traffic in the blocked context')
    }
    await waitForRegionRequests(page, origin, region, requests)
    // The Playwright request event may precede delivery to this CDP session.
    await cdp.send('Runtime.evaluate', { expression: '0' })
    assert.deepEqual(errors, [], 'Page errors during comparison')
    const paintTime = paint.origin + paint.painted
    for (const row of requests) {
      const { request, isOptional } = row
      if (!isOptional) continue
      // Match repeated requests to the same URL in request order.
      row.started = browserStarts.get(`${request.method()} ${request.url()}`)?.shift() ?? row.started
      const pathname = new URL(request.url()).pathname
      // Welcome has its own comparison sample. Only regional work while that painted screen
      // is still mounted can precede the selected comparison.
      const sinceNavigation = row.started - paint.origin
      const paintedWelcome = regional(request.url()) && sinceNavigation >= paint.welcomePainted && sinceNavigation < paint.welcomeEnded
      assert(paintedWelcome || row.started >= paintTime,
        `Optional artwork or code requested before comparison paint: ${pathname}`)
    }
    // A request started before useful paint is foreground even if its body arrives later.
    const foreground = requests.filter(({ started, isOptional }) => !isOptional || started < paintTime)
    const entries = await Promise.all(foreground.map(async ({ request }) => {
      const response = await request.response()
      const name = new URL(request.url()).pathname.slice(base.length) || 'index.html'
      assert(response?.ok(), `Foreground request failed: ${name} (${response?.status() ?? 'no response'})`)
      const raw = await response.body()
      const family = name.startsWith('data/v2/') ? 'data' : name.endsWith('.woff2') ? 'fonts' : 'shell'
      return { name, family, bytes: /\.(woff2|png|jpg)$/.test(name) ? raw.length : gzipBytes(raw) }
    }))
    const sum = (family) => entries.filter((row) => row.family === family).reduce((total, row) => total + row.bytes, 0)
    assert.equal(entries.filter((row) => row.family === 'data').length, 6)
    assert.equal(sum('data'), journey.bytes, 'Browser requests must match the six expected data files')
    const shell = sum('shell')
    const fonts = sum('fonts')
    return { journey, language, theme, width, entry, worker, entries, shell, fonts, data: sum('data'),
      bytes: shell + fonts + sum('data'), paintMs: Math.round(paint.painted - paint.started),
      workerDelay: workerDelay?.toFixed(1) ?? '—' }
  } finally {
    await context.close()
  }
}


async function verifyInstalled(browser, origin, journey, language, theme) {
  const context = await browser.newContext({ viewport: { width: 320, height: 810 }, isMobile: true, hasTouch: true,
    colorScheme: theme, reducedMotion: 'reduce', timezoneId: 'Asia/Kolkata' })
  try {
    if (theme === 'dark') await context.addInitScript((origin) => {
      if (globalThis.location.origin !== origin || globalThis.top !== globalThis ||
        globalThis.localStorage.getItem('mandi-pulse.settings.v1')) return
      globalThis.localStorage.setItem('mandi-pulse.settings.v1', JSON.stringify({ theme: 'dark' }))
    }, origin)
    let fail = true
    await context.route('**/*', (route) => {
      const url = route.request().url()
      if (!url.startsWith(origin + base)) return route.abort()
      if (fail && url.endsWith(`/quotes/${journey.stateId}/${journey.cropId}.json`)) {
        return route.fulfill({ status: 503, body: '{}' })
      }
      return route.continue()
    })
    const page = await context.newPage()
    await page.clock.setFixedTime(new Date(`${journey.arrivalDate}T15:30:00+05:30`))
    const errors = []
    page.on('pageerror', (error) => errors.push(error.message))
    const hindi = language === 'hi'
    const button = (name) => page.getByRole('button', { name, exact: true })
    const comparison = page.locator('.today')
    await pickComparison(page, origin, journey, language, true)
    const retry = button(hindi ? 'फिर कोशिश करें' : 'Retry')
    await retry.waitFor()
    fail = false
    await retry.click()
    await comparison.waitFor()
    await page.waitForFunction(() => globalThis.navigator.serviceWorker.controller)
    const cached = await page.evaluate(`(async () => {
      const names = await caches.keys();
      const shell = await caches.open(names.find((name) => name.startsWith('mandi-pulse-shell-')));
      return (await shell.keys()).map((request) => new URL(request.url).pathname);
    })()`)
    for (const asset of ['hi-comparison', 'en-comparison', 'hi-screens', 'en-screens',
      'NationalMandi', 'NationalTrip', 'NationalHealth', 'GrossPrices', 'About', 'MarketMap', 'Alerts']) {
      assert(cached.some((path) => path.includes(`/assets/${asset}-`)), `Missing shell cache entry for ${asset}`)
    }
    await context.setOffline(true)
    await page.reload()
    await comparison.waitFor()
    assert.equal(await page.locator('html').getAttribute('data-theme'), theme)
    assert.equal(await page.locator('html').getAttribute('lang'), hindi ? 'hi-IN' : 'en-IN')
    await page.waitForFunction(() => globalThis.document.activeElement === globalThis.document.querySelector('.today h1'))

    for (const target of [page.locator('.language-button'), page.locator('.today .context-chips button').first(),
      page.locator('.bottom-nav a').first(), page.locator('.market-heading').first()]) {
      const box = await target.boundingBox()
      assert(box?.width >= 48 && box?.height >= 48, 'Expected at least a 48 × 48 CSS px target')
    }
    const edit = button(hindi ? 'खर्च बदलें' : 'Edit trip').first()
    await edit.click()
    const dialog = page.getByRole('dialog')
    await dialog.waitFor()
    await page.waitForFunction(() => globalThis.document.activeElement === globalThis.document.querySelector('dialog h1'))
    await page.keyboard.press('Escape')
    await dialog.waitFor({ state: 'hidden' })
    await page.waitForFunction(() => globalThis.document.activeElement === globalThis.document.querySelector('.trip-row button'))

    await page.locator('.language-button').click()
    await button(hindi ? 'English English' : 'हिन्दी Hindi').click()
    await page.waitForFunction((lang) => globalThis.document.documentElement.lang === lang, hindi ? 'en-IN' : 'hi-IN')
    await comparison.waitFor()
    await page.locator('.bottom-nav a[href="#/health"]').click()
    await page.locator('.health h1').waitFor()
    await page.waitForFunction(() => globalThis.document.activeElement === globalThis.document.querySelector('.health h1'))
    await page.locator('.health a[href="#/about"]').click()
    await page.locator('.about h1').waitFor()
    assert.deepEqual(errors, [], 'Page errors during installed/offline journey')
    return cached.length
  } finally {
    await context.close()
  }
}

/** Charge minified UTF-8 source-map spans to their source. Gzip operates on the entire file. */
function moduleBytes(dist, name) {
  const path = join(dist, name)
  if (!existsSync(path + '.map')) return []
  const map = JSON.parse(readFileSync(path + '.map', 'utf8'))
  const code = readFileSync(path, 'utf8').split('\n')
  const spans = decode(map.mappings)
  const counts = new Map()
  function add(source, text) {
    const size = Buffer.byteLength(text)
    if (size) counts.set(source, (counts.get(source) ?? 0) + size)
  }
  for (const [index, line] of code.entries()) {
    const segments = spans[index] ?? []
    add('(unmapped)', line.slice(0, segments[0]?.[0] ?? line.length))
    for (const [segmentIndex, [column, source]] of segments.entries()) {
      const file = source === undefined ? '(unmapped)' : relative(web, resolve(dirname(path), map.sources[source]))
      add(file, line.slice(column, segments[segmentIndex + 1]?.[0] ?? line.length))
    }
    if (index < code.length - 1) add('(unmapped)', '\n')
  }
  return [...counts].sort((a, b) => b[1] - a[1])
}

function report(dist, results, worker, precache) {
  console.log(table(['Journey', 'Entry', 'Language', 'Theme', 'Width', 'Worker', 'Requests', 'Shell', 'Fonts',
    'Data', 'Total', 'To paint (ms)', 'Worker script after paint (ms)'],
    results.map((r) => [`${r.journey.districtId}/${r.journey.cropId}`, r.entry, r.language, r.theme, r.width,
      r.worker ? 'on' : 'off', r.entries.length, r.shell, r.fonts, r.data, r.bytes, r.paintMs, r.workerDelay])))
  const shell = new Map()
  for (const { entries, language } of results) {
    for (const { name, bytes, family } of entries) {
      if (family === 'data') continue
      if (!shell.has(name)) shell.set(name, { en: 0, hi: 0 })
      shell.get(name)[language] = bytes
    }
  }
  const rows = [...shell].sort(([a], [b]) => a.localeCompare(b))
  console.log('\n' + table(['Foreground asset', 'English bytes', 'Hindi bytes'],
    rows.map(([name, { en, hi }]) => [name, en, hi])))
  const modules = rows.flatMap(([name, { en, hi }]) => {
    if (!name.endsWith('.js')) return []
    const sizes = moduleBytes(dist, name)
    const rawBytes = sizes.reduce((total, [, bytes]) => total + bytes, 0)
    return sizes.map(([source, bytes]) => [name, source, bytes, (en * bytes / rawBytes).toFixed(1), (hi * bytes / rawBytes).toFixed(1)])
  })
  if (modules.length) {
    console.log('\n' + table(['Chunk', 'Module', 'Minified raw bytes', 'English gzip share (est.)', 'Hindi gzip share (est.)'], modules))
  }
  const precacheBytes = precache.reduce((total, name) => {
    const raw = readFileSync(join(dist, name))
    return total + (/\.(woff2|png)$/.test(name) ? raw.length : gzipBytes(raw))
  }, 0)
  console.log(`\nService worker install fetches ${precache.length} assets (${precacheBytes} bytes) plus the ${gzipBytes(worker)}-byte worker script.`)
  console.log(`\nV2_HINDI_COLD_SHELL_BYTES=${Math.max(...results.filter((r) => r.language === 'hi').map((r) => r.shell + r.fonts))}`)
}

async function run() {
  let data = positionals[0] ? resolve(positionals[0]) : join(work, 'site')
  const dist = values['build-dir'] ? resolve(values['build-dir']) : join(work, 'dist')
  if (!positionals.length) {
    const audit = values['audit-dir'] ? ['--audit-dir', resolve(values['audit-dir'])] : []
    const stage = spawnSync('python3', [join(web, 'scripts/stage-shell-audit.py'), data, ...audit], {
      stdio: 'inherit', env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
    })
    if (stage.error) throw stage.error
    assert.equal(stage.status, 0, 'Audit replay failed')
    if (!existsSync(join(data, 'data/v2/latest.json'))) return
  }
  if (!existsSync(join(data, 'latest.json'))) data = join(data, 'data/v2')
  const journeys = comparisonJourneys(data)
  if (!values['build-dir']) {
    process.chdir(web)
    await build({ mode: 'national', logLevel: 'error', build: { outDir: dist, sourcemap: 'hidden' } })
  }
  const typical = journeys.find(({ stateId, districtId, cropId }) =>
    stateId === 'mp' && districtId === 'mp-ujjain' && cropId === 'soybean')
  assert(typical || !values.throttle, 'Throttled audit requires the Ujjain soybean saved-selection fixture')
  const worker = readFileSync(join(dist, 'sw.js'))
  const precache = JSON.parse(/^const shell = (\[.*\])$/m.exec(worker.toString('utf8'))[1])
  assert(!precache.some(regionalPath), 'Regional assets and code must stay out of install precache')
  const regions = existsSync(join(dist, 'regions/manifest.json')) ? json(dist, 'regions/manifest.json') : {}
  const workerScripts = []
  const server = await startServer(dist, data, workerScripts)
  const origin = `http://127.0.0.1:${server.address().port}`
  try {
    const results = []
    const viewports = values.matrix ? [['light', 320], ['dark', 320], ['light', 430], ['dark', 430]] : [['light', 320]]
    const cases = journeys.map((journey) => ({ entry: 'manual', journey }))
    if (values.throttle) cases.push({ entry: 'saved', journey: typical })
    for (const { entry, journey } of cases) {
      for (const language of ['en', 'hi']) {
        for (const [theme, width] of viewports) {
          for (const enabled of values.throttle ? [false, true] : [false]) {
            const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH,
              args: values['single-process'] ? launchArgs : [] })
            try {
              results.push(await measure(browser, origin, workerScripts, precache, journey, language, theme, width,
                entry, enabled, regions[journey.stateId]))
            } finally {
              await browser.close()
            }
          }
        }
      }
    }
    report(dist, results, worker, precache)
    if (values.verify) {
      const checks = []
      for (const language of ['en', 'hi']) {
        for (const theme of ['light', 'dark']) {
          const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH,
            args: values['single-process'] ? launchArgs : [] })
          try {
            checks.push([language, theme, 'pass', await verifyInstalled(browser, origin, journeys[0], language, theme)])
          } finally {
            await browser.close()
          }
        }
      }
      console.log('\n' + table(['Language', 'Theme', 'Installed/offline, retry, focus, targets', 'Cache entries'], checks))
    }
    if (!values.record) {
      for (const result of results) {
        assert(result.entries.length <= 20 && result.bytes <= 145_000, `${result.language} comparison exceeds cold budget`)
        const files = result.entries.map(({ name }) => name)
        assert(!files.some((name) => name.startsWith('regions/photo/')), 'Cold Welcome must use cached photos only')
        const inactiveLanguage = result.language === 'en' ? 'hi' : 'en'
        assert(files.some((file) => file.startsWith(`assets/${result.language}-comparison-`)))
        assert(!files.some((file) => file.startsWith(`assets/${inactiveLanguage}-comparison-`) || /-screens-[^/]+\.js$/.test(file)),
          'Inactive language and secondary copy must stay off the foreground')
        if (values.throttle && result.entry === 'manual') {
          assert(result.paintMs <= 5_000, 'Comparison exceeded 5 s after crop selection')
        }
      }
    }
  } finally {
    server.close()
  }
}

try {
  await run()
} finally {
  rmSync(work, { recursive: true, force: true })
}
