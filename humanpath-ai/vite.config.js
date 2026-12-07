import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// إعدادات بسيطة: React + منفذ التطوير + بروكسي للـ backend
export default defineConfig({
  plugins: [react()],
  base: './',
  server: {
    port: 5173,
    open: false,
    // أي طلب على /api بيروح للـ FastAPI المحلي (uvicorn على 8000)
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
