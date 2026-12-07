import { defineConfig, devices } from '@playwright/test'

// Port 4183 must be free: several dev servers run on the team's machines. strictPort makes a clash fail loudly.
export default defineConfig({
  testDir: 'e2e',
  timeout: 90_000,
  use: {
    baseURL: 'http://localhost:4183',
    trace: 'retain-on-failure',
    // render on the real GPU when there is one (software WebGL is 5-10x slower and makes timings flaky);
    // without a GPU, Chromium falls back to software rendering as before
    launchOptions: { args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=default'] },
  },
  webServer: {
    command: 'npm run build && npm run preview -- --port 4183 --strictPort',
    url: 'http://localhost:4183',
    reuseExistingServer: false,
    timeout: 180_000,
  },
  projects: [
    { name: 'desktop-1080', use: { ...devices['Desktop Chrome'], viewport: { width: 1920, height: 1080 } } },
    { name: 'projector-720', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 720 } } },
  ],
})
