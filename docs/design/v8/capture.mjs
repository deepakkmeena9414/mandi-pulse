// Offline design checks and screenshot capture. Requires the locked web dependencies.
import assert from 'node:assert/strict'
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
const desktops = [1280, 1440].map(width => ({ width, height: 900 }))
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
      url: url.href, runScripts: 'dangerously', virtualConsole: console,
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
  for (const item of [...plan, ...variants.flatMap(variant =>
    ['welcome', 'today'].map(screen => ({ ...variant, screen, viewport: { width: 1920, height: 900 } })))]) {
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
    }
    if (item.screen === 'setup') assert.equal(doc.querySelectorAll('[data-crop-art]').length, 6)
    if (['stale', 'offline', 'lone'].includes(item.screen)) {
      assert.equal(doc.querySelector('.answer.best'), null)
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
  console.log('PASS ' + plan.length + ' capture variants, eight 1920 px desktop DOM cases, interactions and 27 inline logo previews.')
}

async function capture() {
  assert(process.env.CHROME_PATH, 'Set CHROME_PATH to a local Chrome executable')
  const { chromium } = await import('../../../web/node_modules/playwright-core/index.mjs')
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH, args: ['--disable-background-networking'] })
  try {
    const context = await browser.newContext({
      viewport: phone, deviceScaleFactor: 2, colorScheme: 'dark', offline: true,
      reducedMotion: 'reduce', serviceWorkers: 'block',
    })
    await context.route(/^(?:https?|wss?):\/\//, route => route.abort())
    const page = await context.newPage()
    const failures = []
    page.on('pageerror', error => failures.push(error.message))
    page.on('request', request => {
      if (/^(?:https?|wss?):/i.test(request.url())) failures.push('Unexpected network request')
    })
    await mkdir(output, { recursive: true })
    for (const item of plan) {
      await page.setViewportSize(item.viewport)
      await page.goto(screenURL(item).href, { waitUntil: 'load' })
      await page.waitForFunction(({ screen, lang, theme }) =>
        document.documentElement.dataset.screen === screen && document.documentElement.lang === lang &&
        document.documentElement.dataset.theme === theme, item)
      await page.evaluate(async () => {
        await document.fonts.ready
        window.scrollTo(0, 0)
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
      const png = await page.screenshot({ animations: 'disabled', scale: 'device' })
      assert.equal(png.readUInt32BE(16), item.viewport.width * 2)
      assert.equal(png.readUInt32BE(20), item.viewport.height * 2)
      const file = new URL(imageName(item), output)
      await writeFile(file, png)
      console.log(imageName(item) + ' · ' + png.length + ' bytes')
    }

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

await checkDOM()
if (!process.argv.includes('--check-dom')) await capture()
