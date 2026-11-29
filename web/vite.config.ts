import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

export default defineConfig({
  base: '/mandi-pulse/',
  plugins: [react(), tailwind()],
  test: { setupFiles: ['./src/test-setup.ts'] },
})
