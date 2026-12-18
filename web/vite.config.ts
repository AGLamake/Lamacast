import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { createReadStream, existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig, type Plugin } from 'vitest/config'

const MAPS = fileURLToPath(new URL('../prototype/assets/tacmaps/', import.meta.url))

/** In development the tactical maps of the prototype are served from /maps/. */
function devMaps(): Plugin {
  return {
    name: 'dev-maps',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use('/maps', (request, response, next) => {
        const name = decodeURIComponent((request.url ?? '').split('?')[0].replace(/^\//, ''))
        const file = MAPS + name
        if (!/^[\w ]+\.png$/.test(name) || !existsSync(file)) return next()
        response.setHeader('Content-Type', 'image/png')
        createReadStream(file).pipe(response)
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), devMaps()],
  server: { fs: { allow: ['..'] } },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test-setup.ts'],
  },
})
