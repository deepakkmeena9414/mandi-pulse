// Offline design checks and screenshot capture. Requires the locked web dependencies.
import assert from 'node:assert/strict'
import { deflateSync, inflateSync } from 'node:zlib'
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises'

const prototypeURL = new URL('./prototype.html', import.meta.url)
const logoURL = new URL('./logo/options.html', import.meta.url)
const output = new URL('./screens/', import.meta.url)
const screens = [
  'welcome', 'setup', 'today', 'stale', 'ranked', 'detail', 'trip', 'map', 'alerts', 'health',
  'voice', 'offline', 'error', 'loading', 'empty', 'settings', 'lone', 'calculation', 'lot',
]
const variants = ['hi', 'en'].flatMap(lang => ['light', 'dark'].map(theme => ({ lang, theme })))
const phone = { width: 390, height: 844 }
const desktops = [1280, 1440, 1920].map(width => ({ width, height: 900 }))
const plan = [
  ...screens.flatMap(screen => variants.map(variant => ({ screen, viewport: phone, ...variant }))),
  ...desktops.flatMap(viewport => ['welcome', 'today'].flatMap(screen =>
    variants.map(variant => ({ screen, viewport, ...variant })))),
]
const imageName = item => [item.screen, item.lang, item.theme, item.viewport.width].join('-') + '.png'

function screenURL({ screen, lang, theme }) {
  const url = new URL(prototypeURL)
  const params = new URLSearchParams({ screen, lang })
  if (theme) params.set('theme', theme)
  url.hash = params.toString()
  return url
}

async function checkDOM() {
  const { JSDOM, VirtualConsole } = await import('../../../web/node_modules/jsdom/lib/api.js')
  const html = await readFile(prototypeURL, 'utf8')
  const failures = []
  function open(item, url = screenURL(item)) {
    const console = new VirtualConsole()
    console.on('jsdomError', error => failures.push(error.cause?.message ?? error.message))
    return new JSDOM(html, {
      url: url.href, runScripts: 'dangerously', virtualConsole: console, pretendToBeVisual: true,
      beforeParse(window) {
        window.matchMedia = query => ({
          matches: query.includes('dark') || (query.includes('880px') && item.viewport.width >= 880),
          addEventListener() {},
        })
        window.scrollTo = () => {}
        // jsdom has no top layer. Emulate the native lifecycle for DOM and focus assertions.
        window.HTMLDialogElement.prototype.showModal = function () {
          this.open = true
          this.querySelector('[autofocus]')?.focus()
        }
        window.HTMLDialogElement.prototype.close = function () {
          this.open = false
          this.dispatchEvent(new window.Event('close'))
        }
      },
    }).window
  }

  const images = plan.map(imageName)
  assert.equal(images.length, new Set(images).size, 'One unique file per screen variant')
  for (const item of plan) {
    const w = open(item)
    const doc = w.document
    assert.equal(doc.documentElement.lang, item.lang)
    assert.equal(doc.documentElement.dataset.theme, item.theme)
    assert.equal(doc.documentElement.dataset.screen, item.screen)
    assert.equal(doc.querySelectorAll('main h1').length, 1)
    assert(!doc.querySelector('main').textContent.includes('undefined'))
    assert(!doc.querySelector('[src^=http],a[href^=http],link[href^=http]'))
    const ids = [...doc.querySelectorAll('[id]')].map(element => element.id)
    assert.equal(ids.length, new Set(ids).size, 'Unique IDs in ' + imageName(item))
    if (item.screen === 'today') {
      const answer = doc.querySelector('.answer')
      assert.match(answer.textContent, /₹91,592[\s\S]*₹2,120/)
      assert.match(answer.textContent, item.lang === 'hi' ? /बड़नगर मंडी[\s\S]*उज्जैन मंडी/ : /Badnagar Mandi[\s\S]*Ujjain Mandi/)
      assert.equal(answer.querySelectorAll('.track-row').length, 2)
      assert.equal(doc.querySelectorAll('[data-crop-art]').length, 1)
      assert.equal(Boolean(doc.querySelector('.mini-map')), item.viewport.width >= 880)
    }
    if (item.screen === 'welcome') {
      assert(doc.querySelector('#landing-form'))
      assert.equal(doc.querySelectorAll('.landing-facts .fact').length, 3)
      const preview = doc.querySelector('.landing-price')
      assert.match(preview.textContent, /₹91,592[\s\S]*₹2,120/)
      assert.equal(preview.querySelector('time').dateTime, '2026-12-07')
      assert(preview.hasAttribute('data-tilt'))
    }
    if (item.screen === 'today') assert(doc.querySelector('.answer.signature[data-tilt]'))
    if (item.screen === 'setup') assert.equal(doc.querySelectorAll('[data-crop-art]').length, 6)
    if (['stale', 'offline', 'lone'].includes(item.screen)) {
      assert.equal(doc.querySelector('.answer.best, .answer.signature, [data-tilt]'), null)
      if (item.screen === 'lone') assert.equal(doc.querySelector('.track-row'), null)
      else assert.equal(doc.querySelector('.hero-band time').dateTime, '2026-11-30')
    }
    w.close()
  }

  const fixture = { screen: 'today', lang: 'en', theme: 'light', viewport: phone }
  const first = open({ ...fixture, screen: 'welcome', theme: null })
  assert.equal(first.document.documentElement.dataset.theme, 'light', 'Fresh dark-mode phone opens light')
  first.close()

  const fromHash = new URL(prototypeURL)
  fromHash.searchParams.set('lang', 'en')
  fromHash.hash = 'screen=today&lang=hi&theme=light'
  const w = open(fixture, fromHash)
  const doc = w.document
  const $ = selector => {
    const matches = doc.querySelectorAll(selector)
    assert.equal(matches.length, 1, selector + ' must be unique')
    return matches[0]
  }
  assert.equal(doc.documentElement.lang, 'hi')
  assert.match($('#page-title').textContent, /मंडी/)
  const hashChange = new Promise(resolve => w.addEventListener('hashchange', resolve, { once: true }))
  w.location.hash = 'screen=today&lang=en&theme=dark'
  await hashChange
  assert.equal(doc.documentElement.lang, 'en')
  assert.equal(doc.documentElement.dataset.theme, 'dark')

  const movingCard = $('.answer.signature')
  movingCard.getBoundingClientRect = () => ({ left: 0, top: 0, width: 360, height: 540 })
  const move = () => {
    const event = new w.MouseEvent('pointermove', { bubbles: true, clientX: 360, clientY: 0 })
    Object.defineProperty(event, 'pointerType', { value: 'mouse' })
    movingCard.dispatchEvent(event)
    return new Promise(resolve => w.requestAnimationFrame(resolve))
  }
  await move()
  assert.equal(movingCard.style.getPropertyValue('--tilt-y'), '', 'Reduced or coarse pointer rests')
  w.eval('pointerTilt.matches = true')
  await move()
  assert.equal(movingCard.style.getPropertyValue('--tilt-y'), '2.00deg')
  assert.equal(movingCard.style.getPropertyValue('--tilt-x'), '2.00deg')
  movingCard.dispatchEvent(new w.MouseEvent('pointerout', { bubbles: true }))
  assert.equal(movingCard.style.getPropertyValue('--tilt-y'), '')
  doc.documentElement.setAttribute('data-capture', '')
  await move()
  assert.equal(movingCard.style.getPropertyValue('--tilt-y'), '', 'Capture profile rests')
  doc.documentElement.removeAttribute('data-capture')

  const tripButton = () => $('[data-sheet="trip"]')
  tripButton().click()
  assert($('dialog').open)
  assert.equal(doc.activeElement, $('dialog [autofocus]'))
  const load = $('#trip-form input[name=load]')
  load.value = '25'
  load.dispatchEvent(new w.Event('input', { bubbles: true }))
  assert.match($('#preview-values').textContent, /₹1,14,842/)
  $('#trip-form button[type=submit]').click()
  assert.match($('.amount').textContent, /₹1,14,842/)
  assert.equal(doc.activeElement, tripButton())
  tripButton().click()
  $('[data-action=reset-trip]').click()
  assert.match($('#preview-values').textContent, /₹91,592/)
  $('dialog [data-action=close-sheet]').click()
  assert.match($('.amount').textContent, /₹1,14,842/)
  assert.equal(doc.activeElement, tripButton())
  const backHash = new Promise(resolve => w.addEventListener('hashchange', resolve, { once: true }))
  w.history.back()
  await backHash
  assert.equal(doc.documentElement.lang, 'hi')
  assert.equal(doc.documentElement.dataset.theme, 'light')
  w.close()

  const welcome = open({ ...fixture, screen: 'welcome', viewport: desktops[0] })
  welcome.document.querySelector('#landing-form select[name=crop]').value = 'wheat'
  welcome.document.querySelector('#landing-form button[type=submit]').click()
  assert.equal(welcome.document.documentElement.dataset.screen, 'empty')
  assert.match(welcome.document.querySelector('main').textContent, /Wheat/)
  assert(!welcome.document.querySelector('main .amount'))
  welcome.close()

  const detail = open({ ...fixture, screen: 'detail' })
  detail.document.querySelector('[data-days="7"]').click()
  assert.equal(detail.document.querySelectorAll('#daily-prices > summary').length, 1)
  assert.equal(detail.document.querySelectorAll('#daily-price-table tbody tr').length, 7)
  assert.match(detail.document.querySelector('#daily-price-table').textContent, /No report/)
  detail.close()

  const voice = open({ ...fixture, screen: 'voice', lang: 'hi' })
  voice.document.querySelector('[data-action=voice]').click()
  assert.match(voice.document.querySelector('.voice-panel').textContent, /सोयाबीन किस मंडी में बेचूँ/)
  voice.close()

  const map = open({ ...fixture, screen: 'map' })
  map.document.querySelector('[data-action=pin][data-market="1"]').click()
  map.document.querySelector('button[data-view=detail][data-market="1"]').click()
  assert.equal(map.document.querySelector('#page-title').textContent, 'Nagda Mandi')
  map.close()

  const alerts = open({ ...fixture, screen: 'alerts' })
  alerts.document.querySelector('[name=minimum]').value = '3000'
  alerts.document.querySelector('#alert-form button[type=submit]').click()
  assert.match(alerts.document.querySelector('.preview').textContent, /at least ₹3,000/)
  alerts.close()

  const logo = new JSDOM(await readFile(logoURL, 'utf8')).window
  assert.equal(logo.document.querySelectorAll('.direction').length, 3)
  assert.equal(logo.document.querySelectorAll('img,use,image,link,script').length, 0)
  const logoIds = [...logo.document.querySelectorAll('[id]')].map(element => element.id)
  assert.equal(logoIds.length, new Set(logoIds).size)
  for (const gradient of logo.document.querySelectorAll('[fill^="url("],[stroke^="url("]')) {
    const reference = [gradient.getAttribute('fill'), gradient.getAttribute('stroke')].find(value => value?.startsWith('url('))
    const id = reference?.match(/^url\(#([^)]+)\)$/)?.[1]
    assert(id && gradient.closest('svg').querySelector('#' + id), 'A logo references its own gradient')
  }
  for (const direction of logo.document.querySelectorAll('.direction')) {
    assert.equal(direction.querySelectorAll('svg').length, 9)
    for (const svg of direction.querySelectorAll('svg')) {
      assert(svg.viewBox.baseVal.width > 0)
      assert(svg.querySelector('path'))
    }
    const assets = new URL('./' + direction.id + '/', logoURL)
    assert.equal((await readdir(assets)).length, 9)
    for (const file of await readdir(assets)) {
      const xml = new JSDOM(await readFile(new URL(file, assets), 'utf8'), { contentType: 'image/svg+xml' }).window
      assert.equal(xml.document.documentElement.localName, 'svg')
      assert(xml.document.querySelector('path'))
      xml.close()
    }
  }
  logo.close()
  assert.deepEqual(failures, [])
  console.log('PASS ' + plan.length + ' capture variants, DOM interactions and 27 inline logo previews.')
}

// Decode Chromium's non-interlaced 8-bit PNG, retaining the painted pixel grid.
function decodePng(png) {
  assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a')
  assert.equal(png.toString('ascii', 12, 16), 'IHDR')
  const width = png.readUInt32BE(16)
  const height = png.readUInt32BE(20)
  const channels = { 2: 3, 6: 4 }[png[25]]
  assert(png[24] === 8 && png[28] === 0 && channels, 'Expected an 8-bit RGB or RGBA non-interlaced PNG')
  const chunks = []
  for (let offset = 8; offset + 12 <= png.length;) {
    const length = png.readUInt32BE(offset)
    const kind = png.toString('ascii', offset + 4, offset + 8)
    assert(offset + length + 12 <= png.length, 'Truncated PNG chunk')
    if (kind === 'IDAT') chunks.push(png.subarray(offset + 8, offset + length + 8))
    if (kind === 'IEND') break
    offset += length + 12
  }
  const scanlines = inflateSync(Buffer.concat(chunks))
  const stride = width * channels
  assert.equal(scanlines.length, (stride + 1) * height)
  const painted = Buffer.alloc(stride * height)
  for (let row = 0; row < height; row++) {
    const position = row * stride
    const input = position + row
    const filter = scanlines[input]
    assert(filter <= 4, 'Unknown PNG row filter')
    for (let col = 0; col < stride; col++) {
      const left = col >= channels ? painted[position + col - channels] : 0
      const above = row ? painted[position + col - stride] : 0
      const corner = row && col >= channels ? painted[position + col - stride - channels] : 0
      let prediction = 0
      if (filter === 1) prediction = left
      if (filter === 2) prediction = above
      if (filter === 3) prediction = (left + above) >> 1
      if (filter === 4) {
        const dl = Math.abs(above - corner)
        const da = Math.abs(left - corner)
        const dc = Math.abs(left + above - 2 * corner)
        prediction = dl <= da && dl <= dc ? left : da <= dc ? above : corner
      }
      painted[position + col] = (scanlines[input + col + 1] + prediction) & 255
    }
  }
  return { width, height, channels, painted }
}

// Search for repeated surfaces using edges, so a quiet canvas cannot pass as a
// repeated scene. The 2×2 case catches the reported four-copy desktop capture.
function repeatedGrid({ width, height, channels, painted }) {
  const pixel = (x, y) => (y * width + x) * channels
  const delta = (a, b) => Math.max(Math.abs(painted[a] - painted[b]),
    Math.abs(painted[a + 1] - painted[b + 1]), Math.abs(painted[a + 2] - painted[b + 2]))
  for (const [columns, rows] of [[2, 2], [1, 4], [4, 1], [1, 2], [2, 1]]) {
    const tileWidth = Math.floor(width / columns)
    const tileHeight = Math.floor(height / rows)
    const step = Math.max(2, Math.floor(Math.min(tileWidth, tileHeight) / 140))
    const matches = []
    let samples = 0
    const regions = new Set()
    for (let y = 2; y < tileHeight - 2; y += step) {
      for (let x = 2; x < tileWidth - 2; x += step) {
        const a = pixel(x, y)
        if (Math.max(delta(a, pixel(x + 2, y)), delta(a, pixel(x, y + 2)),
          delta(a, pixel(x - 1, y - 1))) < 24) continue
        samples++
        regions.add(Math.floor(x * 3 / tileWidth) + 3 * Math.floor(y * 3 / tileHeight))
        for (let n = 1; n < columns * rows; n++) {
          const offsetX = Math.floor((n % columns) * width / columns)
          const offsetY = Math.floor(Math.floor(n / columns) * height / rows)
          if (delta(a, pixel(x + offsetX, y + offsetY)) <= 15) matches[n] = (matches[n] ?? 0) + 1
        }
      }
    }
    if (samples >= 48 && regions.size >= 4 &&
      Array.from({ length: columns * rows - 1 }, (_, index) =>
        (matches[index + 1] ?? 0) / samples).every(fraction => fraction >= .92)) {
      return columns + '×' + rows
    }
  }
  return null
}

function assertSingleFrame(png, viewport, label) {
  const image = decodePng(png)
  assert.equal(image.width, viewport.width, label + ' width')
  assert.equal(image.height, viewport.height, label + ' height')
  const repetition = repeatedGrid(image)
  assert.equal(repetition, null, label + ' contains repeated content (' + repetition + ')')
}

function testFrame(columns, rows, flat = false, difference = 0) {
  const width = 192
  const height = 160
  const tileWidth = width / columns
  const tileHeight = height / rows
  const raw = Buffer.alloc((width * 3 + 1) * height)
  for (let y = 0; y < height; y++) {
    const rowStart = (width * 3 + 1) * y
    // Alternating unfiltered and Sub rows exercises both paths in the decoder.
    raw[rowStart] = y % 2
    let last = 0
    for (let x = 0; x < width; x++) {
      const localX = x % tileWidth
      const localY = y % tileHeight
      const value = flat ? 245 : (((localX * 31 + localY * localY + localX * localY * 3) % 211) < 83 ? 60 : 224) +
        (x >= tileWidth || y >= tileHeight ? difference : 0)
      const position = rowStart + 1 + 3 * x
      raw.fill(y % 2 ? (value - last) & 255 : value, position, position + 3)
      last = value
    }
  }
  const header = Buffer.alloc(13)
  header.writeUInt32BE(width)
  header.writeUInt32BE(height, 4)
  header[8] = 8
  header[9] = 2
  function chunk(tag, data) {
    const kind = Buffer.from(tag)
    const result = Buffer.alloc(12 + data.length)
    result.writeUInt32BE(data.length)
    kind.copy(result, 4)
    data.copy(result, 8)
    let crc = 0xffffffff
    for (const value of result.subarray(4, -4)) {
      crc ^= value
      for (let n = 0; n < 8; n++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0)
    }
    result.writeUInt32BE((crc ^ 0xffffffff) >>> 0, result.length - 4)
    return result
  }
  return Buffer.concat([Buffer.from('89504e470d0a1a0a', 'hex'), chunk('IHDR', header),
    chunk('IDAT', deflateSync(raw)), chunk('IEND', Buffer.alloc(0))])
}

function checkFrameGuard() {
  const viewport = { width: 192, height: 160 }
  assertSingleFrame(testFrame(1, 1), viewport, 'Single content frame')
  assertSingleFrame(testFrame(1, 1, true), viewport, 'Quiet canvas')
  for (const [columns, rows] of [[2, 2], [1, 4], [4, 1], [1, 2], [2, 1]]) {
    assert.throws(() => assertSingleFrame(testFrame(columns, rows, false, 4), viewport, 'Tiled fixture'),
      /contains repeated content/)
  }
  assert.throws(() => assertSingleFrame(testFrame(1, 1), { width: 191, height: 160 }, 'Wrong dimensions'), /width/)
}

async function capture() {
  assert(process.env.CHROME_PATH, 'Set CHROME_PATH to a local Chrome executable')
  const { chromium } = await import('../../../web/node_modules/playwright-core/index.mjs')
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH, args: ['--disable-background-networking'] })
  try {
    const context = await browser.newContext({
      viewport: phone, deviceScaleFactor: 1, colorScheme: 'dark', offline: true,
      reducedMotion: 'reduce', serviceWorkers: 'block',
    })
    await context.route(/^(?:https?|wss?):\/\//, route => route.abort())
    const failures = []
    context.on('request', request => {
      if (/^(?:https?|wss?):/i.test(request.url())) failures.push('Unexpected network request')
    })
    await mkdir(output, { recursive: true })
    for (const item of plan) {
      const page = await context.newPage()
      page.on('pageerror', error => failures.push(error.message))
      await page.setViewportSize(item.viewport)
      await page.goto(screenURL(item).href, { waitUntil: 'load' })
      await page.waitForFunction(({ screen, lang, theme }) =>
        document.documentElement.dataset.screen === screen && document.documentElement.lang === lang &&
        document.documentElement.dataset.theme === theme, item)
      await page.evaluate(async () => {
        document.documentElement.setAttribute('data-capture', '')
        await document.fonts.ready
        window.scrollTo(0, 0)
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      })
      const layout = await page.evaluate(() => ({
        width: document.documentElement.scrollWidth,
        controls: [...document.querySelectorAll('button,a[href],summary,select,input:not([type=radio]),.choice')]
          .filter(control => !control.matches('.skip') && control.checkVisibility() && control.getClientRects().length)
          .map(control => ({
            label: control.getAttribute('aria-label') || control.textContent.trim(),
            width: control.getBoundingClientRect().width,
            height: control.getBoundingClientRect().height,
          })),
      }))
      assert(layout.width <= item.viewport.width + 1, imageName(item) + ' has horizontal overflow')
      assert.deepEqual(layout.controls.filter(({ width, height }) => width < 47.9 || height < 47.9), [],
        imageName(item) + ' has undersized targets')

      if (item.screen === 'detail') {
        const summary = page.locator('#daily-prices > summary')
        assert.equal(await summary.count(), 1)
        await summary.click()
        assert.equal(await page.locator('#daily-price-table tbody tr').count(), 30)
        await summary.click()
        await page.evaluate(() => window.scrollTo(0, 0))
      }
      assert.deepEqual(failures, [])
      const session = await context.newCDPSession(page)
      const { width, height } = item.viewport
      // Ask the compositor for one viewport at 1×, with no out-of-view tiles.
      const { data } = await session.send('Page.captureScreenshot', {
        format: 'png', fromSurface: true, captureBeyondViewport: false,
        clip: { x: 0, y: 0, width, height, scale: 1 },
      })
      const png = Buffer.from(data, 'base64')
      assertSingleFrame(png, item.viewport, imageName(item))
      const file = new URL(imageName(item), output)
      await writeFile(file, png)
      console.log(imageName(item) + ' · ' + png.length + ' bytes')
      await page.close()
    }

    const page = await context.newPage()
    await page.goto(logoURL.href)
    await page.evaluate(async () => document.fonts.ready)
    assert(await page.locator('.direction svg').evaluateAll(assets => assets.length === 27 &&
      assets.every(svg => svg.getBBox().width > 0 && svg.getBBox().height > 0)))
    assert.deepEqual(failures, [])
    console.log('PASS Chrome laid out all 27 inline logo previews.')
  } finally {
    await browser.close()
  }
}

checkFrameGuard()
console.log('PASS PNG guard rejects repeated quadrants and strips at valid dimensions.')
await checkDOM()
if (!process.argv.includes('--check-dom')) await capture()
