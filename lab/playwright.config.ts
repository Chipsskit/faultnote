import { defineConfig } from '@playwright/test'

const app = process.env.LAB_APP ?? 'shop'

export default defineConfig({
  testDir: `./tests/${app}`,
  timeout: 10_000,
  // Short limits on purpose: the lab plants slow answers, and nobody wants to wait for them.
  expect: { timeout: 1_500 },
  retries: 1,
  workers: 1,
  outputDir: process.env.LAB_OUTPUT ?? './results',
  reporter: [['../reporter/index.ts', { outputFile: process.env.LAB_UPLOAD ?? './data/latest.json' }]],
  use: {
    baseURL: process.env.LAB_URL ?? 'http://127.0.0.1:4310',
    actionTimeout: 1_500,
    navigationTimeout: 3_000,
    launchOptions: process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {},
  },
})
