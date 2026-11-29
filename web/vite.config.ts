import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitest/config'
import type { Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

function offlineShell(): Plugin {
  return {
    name: 'mandi-pulse-offline-shell',
    apply: 'build',
    generateBundle: {
      order: 'post',
      handler(_options, bundle) {
        const assets = Object.keys(bundle).filter((path) => path === 'index.html' || path.startsWith('assets/')).sort()
        const icons = ['favicon.svg', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png']
        const shell = [...assets, 'manifest.webmanifest', ...icons]
        const worker = readFileSync(new URL('./src/service-worker.js', import.meta.url), 'utf8')
        const manifest = readFileSync(new URL('./public/manifest.webmanifest', import.meta.url))
        const hash = createHash('sha256').update(worker).update(manifest)
        for (const path of assets) {
          const file = bundle[path]!
          hash.update(file.type === 'asset' ? file.source : file.code)
        }
        for (const path of icons) {
          hash.update(readFileSync(fileURLToPath(new URL(`./public/${path}`, import.meta.url))))
        }
        this.emitFile({
          type: 'asset',
          fileName: 'sw.js',
          source: worker.replace("/* @version */ ''", JSON.stringify(hash.digest('hex').slice(0, 16)))
            .replace('/* @shell */ []', JSON.stringify(shell)),
        })
      },
    },
  }
}

export default defineConfig({
  base: '/mandi-pulse/',
  plugins: [react(), tailwind(), offlineShell()],
  test: { setupFiles: ['./src/test-setup.ts'] },
})
