import type { Cause, ConfirmedCause, EvidenceId } from './types'

export const CAUSES: Record<Cause, { label: string; meaning: string }> = {
  product_bug: { label: 'Product bug', meaning: 'The app does the wrong thing' },
  test_bug: { label: 'Outdated test', meaning: 'The app changed on purpose, the test did not' },
  timing: { label: 'Timing', meaning: 'The app is right, but slower than the test waits' },
  environment: { label: 'Environment', meaning: 'A server, account or service around the app is broken' },
  needs_human: { label: 'Needs a person', meaning: 'The evidence does not decide it' },
}

export const CONFIRMABLE: ConfirmedCause[] = ['product_bug', 'test_bug', 'timing', 'environment']

export const EVIDENCE: Record<EvidenceId, string> = {
  error: 'Error',
  test: 'Test code',
  page: 'Page when the test stopped',
  network: 'Network',
  console: 'Browser console',
  commit: 'Commit',
  run: 'Rest of the run',
  history: 'History of this test',
  similar: 'Similar confirmed failures',
}

export const isEvidenceId = (id: string): id is EvidenceId => id in EVIDENCE
