import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En desarrollo (npm run dev) las llamadas a /api y /ws van al servidor del gemelo (src/dashboard/servidor.py).
// En producción el propio servidor sirve la carpeta dist en http://127.0.0.1:8550.
export default defineConfig({
  plugins: [react()],
  base: './',
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8550',
      '/ws': { target: 'ws://127.0.0.1:8550', ws: true },
    },
  },
  build: { outDir: 'dist', chunkSizeWarningLimit: 2500 },
})
