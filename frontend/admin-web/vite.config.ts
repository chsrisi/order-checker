import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import { readFileSync } from 'node:fs'

// Served by nginx at the root since 2.0.0 (T21.2; /console/ before). In development the API
// paths are proxied to a local backend, so the app stays same-origin as in production. A page
// path must not start with one of these (backend/tests/test_nginx_proxy.py).
const backend = process.env.OC_BACKEND ?? 'http://127.0.0.1:8000'
const apiPaths = ['/auth', '/admin', '/outbound', '/items', '/shopee', '/meta', '/v2']

// The console's own version (package.json), shown in the navigation and on the Server page.
const consoleVersion = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')).version as string

export default defineConfig({
  base: '/',
  plugins: [vue()],
  define: { __CONSOLE_VERSION__: JSON.stringify(consoleVersion) },
  server: {
    proxy: {
      ...Object.fromEntries(apiPaths.map((p) => [p, { target: backend, changeOrigin: false }])),
      '/ws': { target: backend.replace(/^http/, 'ws'), ws: true },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['src/test-setup.ts'],
  },
})
