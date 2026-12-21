import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, devices } from '@playwright/test';

const root = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  testDir: path.join(root, 'tests', 'e2e'),
  outputDir: path.join(root, 'frontend', 'test-results'),
  globalSetup: path.join(root, 'tests', 'e2e', 'global-setup.ts'),
  timeout: 75_000,
  expect: { timeout: 12_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [
    ['list'],
    ['html', { outputFolder: path.join(root, 'frontend', 'playwright-report'), open: 'never' }],
    ['json', { outputFile: path.join(root, 'frontend', 'test-results', 'playwright-results.json') }],
  ],
  use: {
    baseURL: 'http://localhost:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'npm run dev',
    cwd: path.join(root, 'frontend'),
    url: 'http://localhost:5173',
    reuseExistingServer: true,
    timeout: 60_000,
    env: {
      ...process.env,
      VITE_OTEL_ENABLED: 'false',
      VITE_GATEWAY_TARGET: 'http://localhost:8080',
      VITE_OIDC_AUTHORITY: process.env.VITE_OIDC_AUTHORITY || 'http://localhost:8090/realms/library',
    },
  },
});
