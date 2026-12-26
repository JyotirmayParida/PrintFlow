import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss(), {
    name: 'local-development-only',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const peer = req.socket.remoteAddress
        if (!peer || !['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(peer)) {
          res.statusCode = 403
          res.end()
          return
        }
        next()
      })
    },
  }],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    cors: false,
    headers: { 'Referrer-Policy': 'same-origin', 'X-Frame-Options': 'DENY' },
    proxy: { '/api': { target: 'http://127.0.0.1:8765', ws: true, changeOrigin: false } },
  },
})
