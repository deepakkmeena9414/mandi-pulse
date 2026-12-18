import { createHash } from 'node:crypto'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitest/config'
import type { Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
import { contentSecurityPolicy } from './build/csp'

const publicRoot = new URL('./public/', import.meta.url)
const regionManifest = 'regions/manifest.json'
const hasRegions = existsSync(new URL(regionManifest, publicRoot))
const regions: Record<string, { art: string; place: { en: string; hi: string }; photo?: string; photoSmall?: { path: string } }> =
  hasRegions ? JSON.parse(readFileSync(new URL(regionManifest, publicRoot), 'utf8')) : {}
const welcomePlaces = [
  Object.keys(regions).join(' '),
  ...(['en', 'hi'] as const).map((language) => Object.values(regions).map(({ place }) => place[language]).join('\n')),
]

function inlineFavicon(): Plugin {
  const svg = readFileSync(new URL('./public/favicon.svg', import.meta.url), 'utf8').trim()
  const url = 'data:image/svg+xml,' + encodeURIComponent(svg)
  return {
    name: 'mandi-pulse-inline-favicon',
    transformIndexHtml: (html) => html.replaceAll('%FAVICON_DATA_URL%', url),
  }
}

function offlineShell(mode: string): Plugin {
  return {
    name: 'mandi-pulse-offline-shell',
    apply: 'build',
    buildStart() {
      // Keep the full opt-in reader available to pilot builds as a lazy entry.
      if (mode === 'national') return
      this.emitFile({
        type: 'chunk',
        name: 'published-v2',
        id: fileURLToPath(new URL('./src/lib/published-v2.ts', import.meta.url)),
        preserveSignature: 'strict',
      })
    },
    generateBundle: {
      order: 'post',
      handler(_options, bundle) {
        const art = Object.keys(bundle).filter((path) =>
          /^assets\/(?:road-to-mandi|grain-in-hands|mandi-yard|crop-growing)-[^/]+\.svg$/.test(path) ||
          /^assets\/(?:RegionArt|ImageCredits|region-manifest|Scene)-[^/]+\.js$/.test(path) ||
          /^assets\/RegionArt-[^/]+\.css$/.test(path))
        const assets = Object.keys(bundle).filter((path) => path === 'index.html' || (path.startsWith('assets/') && !path.endsWith('.map') && !art.includes(path))).sort()
        // Public files are opt-in here. Keep regions/** on the worker's demand path.
        const publicAssets = [
          'apple-touch-icon.png', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png',
          'font-licenses/anek-devanagari.txt', 'font-licenses/noto-sans-devanagari.txt',
        ]
        const shell = [...assets, 'manifest.webmanifest', ...publicAssets]
        const worker = readFileSync(new URL('./src/service-worker.js', import.meta.url), 'utf8')
        const digest = (path: string) => {
          const file = bundle[path]
          const bytes = file ? (file.type === 'asset' ? file.source : file.code)
            : readFileSync(new URL(path, publicRoot))
          return createHash('sha256').update(bytes).digest('hex')
        }
        const optional = [...art, 'favicon.svg']
        if (hasRegions) {
          optional.push(regionManifest)
          for (const { art, photo, photoSmall } of Object.values(regions)) {
            optional.push(art)
            if (photo) optional.push(photo)
            if (photoSmall) optional.push(photoSmall.path)
          }
        }
        const inventory = JSON.stringify({ version: 1, files: Object.fromEntries(optional.sort().map((path) => [path, digest(path)])) })
        const inventoryDigest = createHash('sha256').update(inventory).digest('hex')
        this.emitFile({ type: 'asset', fileName: 'optional-assets.json', source: inventory })
        const digests = shell.map(digest)
        const hash = createHash('sha256').update(worker).update(JSON.stringify([shell, digests, inventoryDigest]))
        this.emitFile({
          type: 'asset',
          fileName: 'sw.js',
          source: `// Optional assets SHA-256: ${inventoryDigest}\n` + worker.replace("/* @version */ ''", JSON.stringify(hash.digest('hex').slice(0, 16)))
            .replace('/* @shell */ []', JSON.stringify(shell))
            .replace('/* @digests */ []', JSON.stringify(digests))
            .replace('/* @art */ []', JSON.stringify(art)),
        })
      },
    },
  }
}

// A static pilot dictionary import would otherwise pull English into the Hindi journey.
function nationalLocale(): Plugin {
  const pilotCopy = '\0national-no-pilot-copy'
  return {
    name: 'mandi-pulse-national-locale',
    enforce: 'pre',
    resolveId(id) {
      return id === './i18n/pilot-copy' ? pilotCopy : null
    },
    load(id) {
      return id === pilotCopy ? 'export const en = undefined, loadHindi = undefined' : null
    },
  }
}

const commit = process.env.GITHUB_SHA ?? ''

export default defineConfig(({ mode }) => ({
  base: '/mandi-pulse/',
  resolve: { alias: mode === 'national' ? [
    // Share a compression context for the modules every first comparison uses.
    { find: './national-entry', replacement: fileURLToPath(new URL('./src/components/NationalFlow.tsx', import.meta.url)) },
    { find: './comparison-startup', replacement: fileURLToPath(new URL('./src/lib/comparison-startup-national.ts', import.meta.url)) },
  ] : [] },
  build: {
    target: ['chrome107', 'edge107', 'firefox104', 'safari16'],
    // Use Vite's native modulepreload / script preload fallback for lazy chunks.
    // Neither entry has static modulepreload links that need a DOM observer.
    modulePreload: { polyfill: false },
    minify: 'terser',
    terserOptions: { compress: { passes: 3 }, safari10: true },
    ...(mode === 'national' ? {
      rollupOptions: { treeshake: {
        // These pure pilot modules must only follow the routes that use their exports.
        moduleSideEffects: (id: string) => !/\/src\/lib\/(published|validate)\.ts$/.test(id),
      } },
    } : {}),
  },
  // Hash the final HTML before the offline shell hashes and precaches it.
  plugins: [react(), tailwind(), inlineFavicon(), mode === 'national' && nationalLocale(), contentSecurityPolicy(), offlineShell(mode)],
  define: {
    __REGION_ART__: JSON.stringify(hasRegions),
    __WELCOME_PLACES__: JSON.stringify(welcomePlaces),
    __APP_BUILD__: JSON.stringify(/^[a-f0-9]{40}$/i.test(commit) ? commit.slice(0, 7) : 'dev'),
  },
  test: { setupFiles: ['./src/test-setup.ts'] },
}))
