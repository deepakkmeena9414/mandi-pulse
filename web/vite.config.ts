import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitest/config'
import type { Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
import { contentSecurityPolicy } from './build/csp'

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
        const assets = Object.keys(bundle).filter((path) => path === 'index.html' || path.startsWith('assets/')).sort()
        const publicAssets = [
          'favicon.svg', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png',
          'font-licenses/anek-devanagari.txt', 'font-licenses/noto-sans-devanagari.txt',
        ]
        const shell = [...assets, 'manifest.webmanifest', ...publicAssets]
        const worker = readFileSync(new URL('./src/service-worker.js', import.meta.url), 'utf8')
        const digests = shell.map((path) => {
          const file = bundle[path]
          const bytes = file ? (file.type === 'asset' ? file.source : file.code)
            : readFileSync(new URL(`./public/${path}`, import.meta.url))
          return createHash('sha256').update(bytes).digest('hex')
        })
        const hash = createHash('sha256').update(worker).update(JSON.stringify([shell, digests]))
        this.emitFile({
          type: 'asset',
          fileName: 'sw.js',
          source: worker.replace("/* @version */ ''", JSON.stringify(hash.digest('hex').slice(0, 16)))
            .replace('/* @shell */ []', JSON.stringify(shell))
            .replace('/* @digests */ []', JSON.stringify(digests)),
        })
      },
    },
  }
}

const commit = process.env.GITHUB_SHA ?? ''

export default defineConfig(({ mode }) => ({
  base: '/mandi-pulse/',
  build: {
    target: ['chrome107', 'edge107', 'firefox104', 'safari16'],
    // Compress the nationwide first comparison within the handset byte gate.
    ...(mode === 'national' ? {
      minify: 'terser',
      terserOptions: { compress: { passes: 3 }, safari10: true },
      rollupOptions: { treeshake: {
        // These pure pilot modules must only follow the routes that use their exports.
        moduleSideEffects: (id: string) => !/\/src\/lib\/(published|validate)\.ts$/.test(id),
      } },
    } : {}),
  },
  // Hash the final HTML before the offline shell hashes and precaches it.
  plugins: [react(), tailwind(), contentSecurityPolicy(), offlineShell(mode)],
  define: {
    __APP_BUILD__: JSON.stringify(/^[a-f0-9]{40}$/i.test(commit) ? commit.slice(0, 7) : 'dev'),
  },
  test: { setupFiles: ['./src/test-setup.ts'] },
}))
