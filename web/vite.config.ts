/// <reference types="vitest/config" />
import path from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// the live Arena (scripts/arena_server.py); without it the twin offers its recorded runs only
const live = { '/live': 'http://127.0.0.1:8502' }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy: live },
  preview: { proxy: live },
  resolve: { alias: { '@': path.resolve(__dirname, './src') } },
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
})
