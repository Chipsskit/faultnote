import { defineConfig, devices } from '@playwright/test'

const database =
  process.env.FAULTNOTE_E2E_DATABASE_URL ?? 'postgresql://faultnote:faultnote@localhost:5432/faultnote_e2e'
const launchOptions = process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}

export default defineConfig({
  testDir: './e2e',
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: { baseURL: 'http://127.0.0.1:8010', trace: 'retain-on-failure', launchOptions },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], launchOptions } },
    { name: 'phone', use: { ...devices['Pixel 7'], launchOptions }, grep: /@phone/ },
  ],
  // The real server with a real database and the built page. Only the model is a stand-in.
  webServer: [
    { command: 'node e2e/fake-model.mjs', url: 'http://127.0.0.1:4010', reuseExistingServer: !process.env.CI },
    {
      command: 'uv run faultnote docs && uv run faultnote demo && uv run faultnote serve --port 8010',
      cwd: '../backend',
      url: 'http://127.0.0.1:8010/healthz',
      timeout: 180_000,
      reuseExistingServer: !process.env.CI,
      env: {
        FAULTNOTE_DATABASE_URL: database,
        FAULTNOTE_DEMO: 'true',
        FAULTNOTE_LLM_BASE_URL: 'http://127.0.0.1:4010/v1',
        FAULTNOTE_LLM_MODEL: 'stand-in',
        FAULTNOTE_LLM_API_KEY: '',
        // The rules would answer most of the lab's failures. These tests want to see the model at work.
        FAULTNOTE_RULES_FIRST: 'false',
      },
    },
  ],
})
