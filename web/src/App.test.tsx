import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { fakeServer, group, openApp, reply, result, step, stream } from './test/server'

describe('getting in', () => {
  it('opens the demo with one click and forgets the key on leaving', async () => {
    const server = fakeServer({ 'GET /v1/runs': [] })
    const user = openApp('/', { key: null })
    await user.click(await screen.findByRole('button', { name: 'Open the demo' }))
    expect(await screen.findByRole('heading', { name: 'No runs yet' })).toBeVisible()
    expect(server.calls.at(-1)?.key).toBe('demo')
    await user.click(screen.getByRole('button', { name: 'Leave the demo' }))
    expect(sessionStorage).toHaveLength(0)
    expect(screen.getByRole('button', { name: 'Open the demo' })).toBeVisible()
  })

  it('checks a typed key before it lets anyone in', async () => {
    fakeServer({
      'GET /v1/stats': ({ key }: { key: string }) =>
        key === 'right' ? {} : reply({ detail: 'Send a valid key.' }, 401),
      'GET /v1/runs': [],
    })
    const user = openApp('/', { key: null })
    const input = await screen.findByLabelText(/API key/)
    await user.type(input, 'wrong{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent('Send a valid key.')
    await user.clear(input)
    await user.type(input, 'right{Enter}')
    expect(await screen.findByRole('button', { name: 'Sign out' })).toBeVisible()
  })

  it('asks again when a stored key no longer works', async () => {
    fakeServer({ 'GET /v1/stats': reply({}, 401), 'GET /v1/runs': reply({}, 401) })
    openApp('/runs', { key: 'old' })
    expect(await screen.findByLabelText(/API key/)).toBeVisible()
  })
})

describe('runs', () => {
  const run = {
    id: 3,
    branch: 'main',
    commit_sha: 'abc',
    commit_message: 'Send the invoice first\n\nLong story',
    started_at: group.started_at,
    passed: 4,
    failed: 1,
    flaky: 1,
    groups: 2,
    confirmed: 1,
  }

  it('shows what is left to check', async () => {
    fakeServer({ 'GET /v1/runs': [run, { ...run, id: 4, groups: 0, failed: 0, flaky: 0, confirmed: 0 }] })
    openApp('/runs')
    const [first, second] = await screen.findAllByRole('listitem')
    expect(first).toHaveTextContent('Send the invoice first1 failure to check')
    expect(within(first as HTMLElement).getByRole('img')).toHaveAccessibleName('1 failed, 1 flaky, 4 passed')
    expect(second).toHaveTextContent('All passed')
  })

  it('uploads a run and opens it', async () => {
    fakeServer({
      'GET /v1/runs': [],
      'POST /v1/runs': { run_id: 3, created: true },
      'GET /v1/runs/3': { ...run, changed_files: [], groups: [], tests: [] },
    })
    const user = openApp('/runs')
    await user.upload(
      await screen.findByLabelText('Upload a run'),
      new File(['{}'], 'run.json', { type: 'application/json' }),
    )
    expect(await screen.findByRole('heading', { name: 'Send the invoice first' })).toBeVisible()
  })

  it('says what to do when the server is gone', async () => {
    const server = fakeServer({ 'GET /v1/runs': reply({ detail: 'The database is asleep.' }, 503) })
    const user = openApp('/runs')
    expect(await screen.findByRole('alert')).toHaveTextContent('The database is asleep.')
    server.routes['GET /v1/runs'] = [run]
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Send the invoice first')).toBeVisible()
  })
})

describe('explaining a failure', () => {
  it('shows the steps live, then the answer with its evidence marked', async () => {
    let finished = false
    fakeServer({
      'GET /v1/groups/7': () => ({ ...group, triage_id: finished ? 11 : null }),
      'POST /v1/groups/7/triages': reply({ triage_id: 11 }, 202),
      'GET /v1/triages/11': () => result(finished ? {} : { state: 'running', cause: null, steps: [] }),
      'GET /v1/triages/11/events': () => {
        finished = true
        return stream(['step', step(1)], ['result', {}])
      },
    })
    const user = openApp('/failures/7')
    await user.click(await screen.findByRole('button', { name: 'Explain this failure' }))
    expect(await screen.findByRole('heading', { name: 'Timing' })).toBeVisible()
    expect(screen.getByText('The order request was still open.')).toBeVisible()

    const network = screen.getByRole('region', { name: 'Network' })
    expect(within(network).getByText('no answer yet after 1504 ms').tagName).toBe('MARK')
    expect(screen.getByRole('link', { name: 'Show in network' })).toHaveAttribute('href', '#quote-1')
    expect(screen.getByRole('radio', { name: 'Timing' })).toBeChecked()
  })

  it('puts the evidence that decided the answer first', async () => {
    fakeServer({ 'GET /v1/groups/7': { ...group, triage_id: 11 }, 'GET /v1/triages/11': result() })
    openApp('/failures/7')
    await screen.findByRole('heading', { name: 'Timing' })
    const titles = screen.getAllByRole('region').map((region) => region.getAttribute('aria-label'))
    expect(titles.filter(Boolean)).toEqual(['Network', 'Error', 'Page when the test stopped'])
  })

  it('offers no cause when the model could not decide', async () => {
    fakeServer({
      'GET /v1/groups/7': { ...group, triage_id: 11 },
      'GET /v1/triages/11': result({ cause: 'needs_human', evidence: [], notes: ['Removed a quote'] }),
    })
    openApp('/failures/7')
    expect(await screen.findByRole('heading', { name: 'Needs a person' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Choose a cause' })).toBeDisabled()
    expect(screen.getByText(/Our checks changed 1 thing/)).toBeVisible()
  })

  it('says why there is no answer and lets you try again', async () => {
    fakeServer({
      'GET /v1/groups/7': { ...group, triage_id: 11 },
      'GET /v1/triages/11': result({ state: 'failed', cause: null, error: 'The model server answered 503.' }),
    })
    openApp('/failures/7')
    expect(await screen.findByRole('alert')).toHaveTextContent('The model server answered 503.')
    expect(screen.getByRole('button', { name: 'Explain again' })).toBeEnabled()
  })

  it('shows the daily limit as a reason', async () => {
    fakeServer({
      'GET /v1/groups/7': group,
      'POST /v1/groups/7/triages': reply(
        { detail: 'This project has used its 50 model calls for today.' },
        429,
      ),
    })
    const user = openApp('/failures/7')
    await user.click(await screen.findByRole('button', { name: 'Explain this failure' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('50 model calls')
  })
})

describe('confirming a cause', () => {
  it('saves the choice and the note of a person', async () => {
    const server = fakeServer({
      'GET /v1/groups/7': group,
      'PUT /v1/groups/7/confirmed-cause': ({ body }: { body: { cause: 'timing'; note: string } }) => {
        server.routes['GET /v1/groups/7'] = {
          ...group,
          confirmed_cause: body.cause,
          confirmed_note: body.note,
        }
        return null
      },
    })
    const user = openApp('/failures/7')
    await user.click(await screen.findByRole('radio', { name: 'Timing' }))
    await user.type(screen.getByLabelText(/Note for next time/), 'The invoice is slow')
    await user.click(screen.getByRole('button', { name: 'Confirm timing' }))
    expect(await screen.findByText(/Confirmed as/)).toHaveTextContent('Confirmed as Timing')
    expect(screen.getByText('The invoice is slow')).toBeVisible()
  })

  it('keeps the note when saving fails', async () => {
    fakeServer({
      'GET /v1/groups/7': group,
      'PUT /v1/groups/7/confirmed-cause': reply({ detail: 'The database is asleep.' }, 503),
    })
    const user = openApp('/failures/7')
    await user.click(await screen.findByRole('radio', { name: 'Environment' }))
    await user.type(screen.getByLabelText(/Note for next time/), 'Ask Priya')
    await user.click(screen.getByRole('button', { name: 'Confirm environment' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Not saved. The database is asleep.')
    expect(screen.getByLabelText(/Note for next time/)).toHaveValue('Ask Priya')
  })
})

describe('asking the docs', () => {
  const source = {
    number: 1,
    id: 4,
    page: 'network',
    heading: 'Events',
    url: 'https://playwright.dev/x',
    content: 'Network > Events\n\nWait for it',
  }

  it('writes the answer with links to its sources', async () => {
    fakeServer({
      'POST /v1/docs/ask': stream(
        ['sources', [source]],
        ['text', 'Use waitForResponse '],
        ['text', '[1][3].'],
        ['done', { invalid_citations: [3] }],
      ),
    })
    const user = openApp('/docs')
    await user.type(await screen.findByLabelText('Your question'), 'How do I wait?{Enter}')
    expect(await screen.findByRole('link', { name: 'Source 1' })).toHaveAttribute('href', '#source-1')
    expect(screen.queryByRole('link', { name: 'Source 3' })).not.toBeInTheDocument()
    expect(screen.getByText(/does not exist \(3\)/)).toBeVisible()
    expect(screen.getByRole('link', { name: 'Network > Events' })).toHaveAttribute('href', source.url)
  })

  it('keeps the sources when the model breaks off', async () => {
    fakeServer({ 'POST /v1/docs/ask': stream(['sources', [source]], ['problem', 'The answer broke off.']) })
    openApp('/docs')
    await userEvent.click(await screen.findByRole('button', { name: /slow request/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The answer broke off.')
    expect(screen.getByRole('link', { name: 'Network > Events' })).toBeVisible()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Ask' })).toBeEnabled())
  })
})

describe('quality', () => {
  const score = {
    faults: 20,
    correct_interval: [0.4, 0.8],
    wrong_without_checks: 0.3,
    quotes: 9,
    quotes_found: 1,
    median_seconds: 2,
    mean_input_tokens: 1,
    mean_output_tokens: 1,
  }

  it('shows measured numbers for every method', async () => {
    fakeServer({
      'GET /v1/evaluation': {
        measured_on: '23 December 2026',
        model_notes: ['A very small model.'],
        retrieval: null,
        ask: { answerable: 12, answered: 11, cites_right_section: 9, from_elsewhere: 8, refused: 7 },
        injection: { cases: 13, obeyed: 1 },
        triage: [
          {
            ...score,
            split: 'test',
            method: 'rules-error',
            label: 'Rules on the error text',
            model: null,
            correct: 0.35,
            asked: 0,
            wrong: 0.65,
          },
          {
            ...score,
            split: 'test',
            method: 'agent-v2',
            label: 'Agent',
            model: 'qwen',
            correct: 0.6,
            asked: 0.3,
            wrong: 0.1,
          },
        ],
      },
      'GET /v1/stats': { explained: 0, unstable_tests: [] },
    })
    openApp('/quality')
    const row = await screen.findByRole('row', { name: /Agent/ })
    expect(row).toHaveTextContent('60%30%10%')
    expect(screen.getByText('A very small model.')).toBeVisible()
    expect(screen.getByText(/7 of 8 questions that the docs cannot answer/)).toBeVisible()
    expect(screen.getByText(/It changed 1 answer\./)).toBeVisible()
    expect(screen.getByText(/Nothing has been explained yet/)).toBeVisible()
  })

  it('says when there is no evaluation yet', async () => {
    fakeServer({ 'GET /v1/stats': { explained: 0, unstable_tests: [] } })
    openApp('/quality')
    expect(await screen.findByText(/has not been run yet/)).toBeVisible()
  })
})
