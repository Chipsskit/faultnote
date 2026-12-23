import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import { App } from '../App'
import type { Config, GroupDetail, TriageResult, TriageStep } from '../lib/types'

type StoredTriage = TriageResult & { steps: TriageStep[] }
type Answer = (request: { body: unknown; key: string | null }) => unknown
export type Routes = Record<string, unknown>

/** Marks an answer that is not a plain 200 with JSON. */
export const reply = (body: unknown, status: number) => Response.json(body, { status })

export const stream = (...events: [name: string, data: unknown][]) =>
  new Response(events.map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`).join(''))

export const config: Config = { demo_key: 'demo', model: 'qwen', method: 'workflow', prompt_version: 'v2' }

/** Replaces `fetch`. Routes look like { 'GET /v1/runs': [...] } and may be functions. */
export function fakeServer(routes: Routes) {
  const calls: { route: string; body: unknown; key: string | null }[] = []
  const all: Routes = { 'GET /v1/config': config, 'GET /v1/stats': {}, ...routes }
  vi.stubGlobal('fetch', (path: string, init: RequestInit = {}) => {
    const route = `${init.method ?? 'GET'} ${path}`
    const body = typeof init.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined
    const key = new Headers(init.headers).get('x-api-key')
    calls.push({ route, body, key })
    const answer = all[route]
    if (answer === undefined) return Promise.resolve(reply({ detail: 'There is no such thing.' }, 404))
    const result = typeof answer === 'function' ? (answer as Answer)({ body, key }) : answer
    if (result instanceof Response) return Promise.resolve(result.clone())
    return Promise.resolve(result === null ? new Response(null, { status: 204 }) : Response.json(result))
  })
  return { calls, routes: all, count: (route: string) => calls.filter((call) => call.route === route).length }
}

/** The whole app at one address, signed in with the demo key. */
export function openApp(address: string, { key = 'demo' }: { key?: string | null } = {}) {
  if (key) sessionStorage.setItem('faultnote.api-key', key)
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queries}>
      <MemoryRouter initialEntries={[address]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

export const group: GroupDetail = {
  id: 7,
  run_id: 3,
  title: 'expect(locator).toBeVisible() failed',
  commit_message: 'Send the invoice first',
  started_at: '2026-12-22T18:00:00Z',
  confirmed_cause: null,
  confirmed_note: '',
  tests: [{ title: 'places an order', status: 'failed' }],
  evidence: {
    error: 'Error: expect(locator).toBeVisible() failed',
    page: '- button "Place order"',
    network:
      'GET / -> 200 after 5 ms\nPOST /api/orders -> no answer yet after 1504 ms, when the test stopped',
  },
  history: [
    { started_at: '2026-12-21T18:00:00Z', status: 'passed' },
    { started_at: '2026-12-22T12:00:00Z', status: 'flaky' },
  ],
  triage_id: null,
}

export const step = (id: number, changes: Partial<TriageStep> = {}): TriageStep => ({
  id,
  kind: 'model',
  name: 'qwen',
  detail: '',
  input_tokens: 1200,
  output_tokens: 90,
  cost_usd: null,
  latency_ms: 2400,
  error: null,
  ...changes,
})

export const result = (changes: Partial<StoredTriage> = {}): StoredTriage => ({
  id: 11,
  group_id: 7,
  state: 'done',
  method: 'workflow',
  model: 'qwen',
  prompt_version: 'v2',
  cause: 'timing',
  summary: 'The order request was still open.',
  next_step: 'Wait for the response in the test.',
  evidence: [{ source: 'network', quote: 'no answer yet after 1504 ms' }],
  notes: [],
  error: null,
  steps: [step(1)],
  ...changes,
})
