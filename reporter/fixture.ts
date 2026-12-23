import { test as base, type Request } from '@playwright/test'
import { ACTIVITY_ATTACHMENT, type PageActivity } from './types'

const MAX_ENTRIES = 40
const MAX_BODY = 400

/** Page assets say little about why a test failed. */
const INTERESTING = new Set(['document', 'fetch', 'xhr'])

/**
 * Use this `test` in place of Playwright's own. It listens to the page and, only when a test
 * fails, attaches the console errors and the network calls. The reporter picks them up.
 */
export const test = base.extend<{ recordActivity: void }>({
  recordActivity: [
    async ({ page }, use, testInfo) => {
      const console: string[] = []
      const calls = new Map<Request, { started: number; ended?: number; error?: string }>()

      page.on('console', (message) => {
        if (message.type() === 'error' || message.type() === 'warning') {
          console.push(`${message.type()}: ${message.text()}`)
        }
      })
      page.on('pageerror', (error) => console.push(`uncaught: ${error.message}`))
      page.on('request', (request) => {
        if (INTERESTING.has(request.resourceType())) calls.set(request, { started: Date.now() })
      })
      page.on('requestfinished', (request) => {
        const call = calls.get(request)
        if (call) call.ended = Date.now()
      })
      page.on('requestfailed', (request) => {
        const call = calls.get(request)
        if (!call) return
        call.ended = Date.now()
        call.error = request.failure()?.errorText
      })

      await use()

      if (testInfo.status === testInfo.expectedStatus) return
      const now = Date.now()
      const activity: PageActivity = { console: console.slice(-MAX_ENTRIES), requests: [] }
      for (const [request, call] of [...calls].slice(-MAX_ENTRIES)) {
        // A call that never ended has no response to wait for.
        const response = call.ended && !call.error ? await request.response() : null
        const status = response?.status() ?? null
        activity.requests.push({
          method: request.method(),
          url: request.url(),
          status,
          duration_ms: (call.ended ?? now) - call.started,
          ...(call.error && { error: call.error }),
          ...(status !== null && status >= 400 && { body: await bodyStart(response) }),
        })
      }
      await testInfo.attach(ACTIVITY_ATTACHMENT, {
        body: JSON.stringify(activity),
        contentType: 'application/json',
      })
    },
    { auto: true },
  ],
})

export { expect } from '@playwright/test'

async function bodyStart(response: { text(): Promise<string> } | null): Promise<string> {
  try {
    return ((await response?.text()) ?? '').slice(0, MAX_BODY)
  } catch {
    return '' // The page has already moved on and the browser dropped the body.
  }
}
