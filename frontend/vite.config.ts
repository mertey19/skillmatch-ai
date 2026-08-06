import path from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

/**
 * The app always talks to a same-origin `/api/v1`, whether it is served by the
 * dev server, by `vite preview` (which the Playwright suite uses) or by nginx
 * in the container. Only the proxy target differs.
 */
const apiProxy = {
  '/api': {
    target: process.env.VITE_DEV_API_PROXY ?? 'http://127.0.0.1:8000',
    changeOrigin: true,
  },
}

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: apiProxy,
  },
  preview: {
    port: 4173,
    strictPort: true,
    proxy: apiProxy,
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    rollupOptions: {
      output: {
        // Charts are only needed on the results routes; keeping them in their
        // own chunk stops the landing page from paying for recharts.
        manualChunks: {
          react: ['react', 'react-dom', 'react-router-dom'],
          charts: ['recharts'],
          query: ['@tanstack/react-query'],
        },
      },
    },
  },
})
