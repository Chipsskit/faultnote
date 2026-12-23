import { dollars, seconds } from '../lib/format'
import type { TriageStep } from '../lib/types'
import './TriageSteps.css'

const TOOL_NAMES: Record<string, string> = {
  get_page: 'Looked at the page',
  get_network: 'Looked at the network calls',
  get_console: 'Looked at the browser console',
  get_commit: 'Read the commit',
  get_run: 'Looked at the rest of the run',
  get_test_history: 'Checked the history of the test',
  find_similar_failures: 'Searched for similar failures',
  search_docs: 'Searched the Playwright docs',
}

function describe(step: TriageStep): string {
  switch (step.kind) {
    case 'evidence':
      return `Collected the evidence: ${step.detail}`
    case 'rule':
      return `A written rule answered: ${step.detail}`
    case 'model':
      return `${step.name} answered`
    case 'tool':
      return TOOL_NAMES[step.name] ?? `Tried a tool that does not exist: ${step.name}`
    case 'check':
      return step.detail || `Check: ${step.name}`
  }
}

/** The trace of one explanation: what was done, how long it took and what it cost. */
export function TriageSteps({ steps }: { steps: TriageStep[] }) {
  return (
    <ol className="steps">
      {steps.map((step) => (
        <li key={step.id} className={step.error ? 'step step-problem' : 'step'}>
          <span className="step-text">{describe(step)}</span>
          {step.error && <span className="step-error">{step.error}</span>}
          {step.kind === 'model' && (
            <span className="step-numbers">
              {seconds(step.latency_ms)}, {step.input_tokens} tokens in, {step.output_tokens} out
              {step.cost_usd !== null && `, ${dollars(step.cost_usd)}`}
            </span>
          )}
        </li>
      ))}
    </ol>
  )
}
