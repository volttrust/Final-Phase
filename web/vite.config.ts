/// <reference types="vitest/config" />
import path from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// the twin's back end (scripts/arena_server.py): live attacks and the operator desk; without it the twin offers its recorded runs only
const backend = { '/live': 'http://127.0.0.1:8502', '/ops': 'http://127.0.0.1:8502' }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy: backend },
  preview: { proxy: backend },
  resolve: { alias: { '@': path.resolve(__dirname, './src') } },
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
})
