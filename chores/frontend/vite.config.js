import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))

/** Parse `## X.Y.Z` headers out of CHANGELOG.md at build time so the frontend
 * can ship a "what's new" popup without a runtime fetch. */
function loadChangelogEntries() {
  // No try/catch: a missing CHANGELOG.md must fail the build, not ship an
  // empty popup (the Docker build once left it out without anyone noticing).
  const raw = readFileSync(resolve(__dirname, '../CHANGELOG.md'), 'utf-8')
  const entries = []
  let current = null
  for (const line of raw.split('\n')) {
    const m = line.match(/^##\s+(\d+\.\d+\.\d+)\s*$/)
    if (m) {
      if (current) entries.push(current)
      current = { version: m[1], body: [] }
    } else if (current) {
      current.body.push(line)
    }
  }
  if (current) entries.push(current)
  return entries.map((e) => ({ version: e.version, body: e.body.join('\n').trim() }))
}

export default defineConfig({
  plugins: [react()],
  base: './',  // relative paths so assets load correctly under HA ingress
  define: {
    __APP_CHANGELOG__: JSON.stringify(loadChangelogEntries()),
    __APP_ID__: JSON.stringify('chores'),
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
  server: {
    proxy: {
      '/api': 'http://localhost:8100',
    },
  },
})
