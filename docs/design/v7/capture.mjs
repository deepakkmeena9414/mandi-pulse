// Run from any directory with the locked web dependencies and CHROME_PATH.
import assert from 'node:assert/strict'
import { mkdir, stat } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { chromium } from '../../../web/node_modules/playwright-core/index.mjs'

const screens = [
  'welcome', 'setup', 'today', 'stale', 'ranked', 'detail', 'trip', 'map', 'alerts', 'health',
  'voice', 'offline', 'error', 'loading', 'empty', 'settings', 'lone', 'calculation', 'lot',
]
const variants = [['hi', 'light'], ['en', 'light'], ['hi', 'dark']]
const screenshotDirectory = new URL('./screens/', import.meta.url)
const prototypeURL = new URL('./prototype.html', import.meta.url)
const logoURL = new URL('./logo/sheet.html', import.meta.url)
const mobileViewport = { width: 390, height: 844 }
const desktopViewport = { width: 1280, height: 900 }
assert(process.env.CHROME_PATH, 'CHROME_PATH must name an installed Chrome or Chromium executable')
await mkdir(screenshotDirectory, { recursive: true })

const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH,
  args: [
    '--disable-background-networking',
    ...(process.argv.includes('--single-process')
      ? ['--single-process', '--disable-gpu', '--disable-software-rasterizer', '--use-gl=disabled']
      : []),
  ],
})
try {
  const context = await browser.newContext({
    viewport: mobileViewport, deviceScaleFactor: 2, colorScheme: 'dark',
    offline: true, reducedMotion: 'reduce', serviceWorkers: 'block',
  })
  await context.route(/^(?:https?|wss?):\/\//, route => route.abort())
  const page = await context.newPage()
  const failures = []
  page.on('pageerror', error => failures.push(error.message))
  page.on('request', request => {
    if (/^(?:https?|wss?):/i.test(request.url())) failures.push('Unexpected network request')
  })
  async function open(screen, lang = 'en', theme = 'light', viewport = mobileViewport) {
    const url = new URL(prototypeURL)
    url.searchParams.set('screen', screen)
    url.searchParams.set('lang', lang)
    if (theme) url.searchParams.set('theme', theme)
    await page.setViewportSize(viewport)
    await page.goto(url.href)
    await page.locator('main h1').waitFor()
    await page.evaluate(async () => document.fonts.ready)
  }

  async function checkLayout(label) {
    const layout = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth > innerWidth + 1,
      small: Array.from(document.querySelectorAll('a[href],button,summary,input:not([type=radio]),select,.choice'))
        .filter(element => !element.matches('.skip') && element.checkVisibility() && element.getClientRects().length !== 0)
        .map(element => ({ label: element.getAttribute('aria-label') || element.textContent.trim(),
          rect: element.getBoundingClientRect().toJSON() }))
        .filter(({rect}) => rect.width < 47.9 || rect.height < 47.9).map(({label}) => label),
    }))
    assert(!layout.overflow, label + ' has horizontal overflow')
    assert.deepEqual(layout.small, [], label + ' has undersized targets')
  }

  async function capture(screen, lang, theme, viewport) {
    await open(screen, lang, theme, viewport)
    await checkLayout(screen + ' ' + lang + ' ' + theme)
    // Measure the tall review frame before capture so the fixed mobile nav sits below the content.
    const height = await page.evaluate(() => document.documentElement.scrollHeight)
    await page.setViewportSize({ width: viewport.width, height: Math.max(height, viewport.height) })
    const name = screen + '-' + lang + '-' + theme + '-' + viewport.width + '.png'
    const file = new URL(name, screenshotDirectory)
    await page.screenshot({ path: fileURLToPath(file), fullPage: true, animations: 'disabled' })
    console.log(name + ' · ' + (await stat(file)).size + ' bytes')
  }

  await open('welcome', 'en', null)
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'light', 'Clean dark phone opens in light')
  await page.keyboard.press('Tab')
  assert.equal(await page.locator(':focus').getAttribute('href'), '#page-title')
  await page.keyboard.press('Enter')
  assert.equal(await page.locator(':focus').getAttribute('id'), 'page-title')
  await page.locator('a[data-view=setup]').click()
  await page.locator('#setup-form button[type=submit]').click()
  assert.match(await page.locator('.answer').innerText(), /₹91,592[\s\S]*₹2,120[\s\S]*Ujjain Mandi/)
  await page.locator('.hero-footer a[data-view=trip]').click()
  await page.locator('input[name=load]').fill('25')
  await page.locator('#trip-form button[type=submit]').click()
  assert.match(await page.locator('.amount').innerText(), /₹1,14,842/)
  assert.equal(await page.locator(':focus').getAttribute('data-view'), 'trip')

  await open('today', 'en', 'light')
  await page.locator('.hero-footer [data-view=calculation]').click()
  assert.match(await page.locator('main').innerText(), /₹1,408[\s\S]*₹91,592[\s\S]*FAQ/)
  await open('stale')
  assert.match(await page.locator('.quote-strip').innerText(), /30 Nov 2026/)
  assert.equal(await page.locator('.answer.best').count(), 0)
  await open('lone')
  assert.equal(await page.locator('.answer.best, .row-btn').count(), 0)
  await open('offline')
  assert.match(await page.locator('.answer').innerText(), /30 Nov 2026/)
  await open('detail')
  await page.locator('[data-days="7"]').click()
  await page.getByText('Daily prices table', { exact:true }).click()
  assert.equal(await page.locator('tbody tr').count(), 7)
  assert.match(await page.locator('tbody').innerText(), /No report/)
  await open('voice')
  await page.locator('[data-action=voice]').click()
  assert.match(await page.locator('.voice-center').innerText(), /Where could I sell soybean/)
  await open('settings', 'hi', 'light')
  await page.locator('[data-theme-value=dark]').click()
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark')
  await page.reload()
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark')
  for (const [lang, theme] of [...variants, ['en', 'dark']]) {
    for (const screen of screens) {
      await open(screen, lang, theme, { width: 320, height: 820 })
      await checkLayout(screen + ' ' + lang + ' ' + theme + ' at 320')
    }
  }

  if (!process.argv.includes('--verify-only')) {
    for (const screen of screens) {
      for (const [lang, theme] of variants) await capture(screen, lang, theme, mobileViewport)
    }
    for (const lang of ['hi', 'en']) await capture('today', lang, 'light', desktopViewport)
  }

  await page.goto(logoURL.href)
  assert(await page.locator('img').evaluateAll(images => images.every(image => image.complete && image.naturalWidth > 0)))
  assert.deepEqual(failures, [])
} finally {
  await browser.close()
}
