/** What the API sends. The backend's side of this contract is in `backend/src/faultnote/api/`. */

export type ConfirmedCause = 'product_bug' | 'test_bug' | 'timing' | 'environment'
export type Cause = ConfirmedCause | 'needs_human'
export type TestStatus = 'passed' | 'failed' | 'flaky' | 'skipped'
export type TriageState = 'queued' | 'running' | 'done' | 'failed'

export interface Config {
  demo_key: string | null
  model: string | null
  method: 'rule' | 'workflow' | 'agent'
  prompt_version: string
}

export interface RunSummary {
  id: number
  branch: string
  commit_sha: string
  commit_message: string
  started_at: string
  passed: number
  failed: number
  flaky: number
  groups: number
  confirmed: number
}

export interface GroupSummary {
  id: number
  title: string
  failures: number
  confirmed_cause: ConfirmedCause | null
  triage_id: number | null
  triage_state: TriageState | null
  triage_cause: Cause | null
  triage_summary: string | null
}

export interface RunDetail {
  id: number
  branch: string
  commit_sha: string
  commit_message: string
  changed_files: string[]
  started_at: string
  groups: GroupSummary[]
  tests: { test_key: string; title: string; status: TestStatus; duration_ms: number; retries: number }[]
}

export type EvidenceId =
  'error' | 'test' | 'page' | 'network' | 'console' | 'commit' | 'run' | 'history' | 'similar'

export interface GroupDetail {
  id: number
  run_id: number
  title: string
  commit_message: string
  started_at: string
  confirmed_cause: ConfirmedCause | null
  confirmed_note: string
  tests: { title: string; status: TestStatus }[]
  evidence: Partial<Record<EvidenceId, string>>
  history: { started_at: string; status: TestStatus }[]
  triage_id: number | null
}

export interface Quote {
  source: string
  quote: string
}

export interface TriageStep {
  id: number
  kind: 'evidence' | 'rule' | 'model' | 'tool' | 'check'
  name: string
  detail: string
  input_tokens: number | null
  output_tokens: number | null
  cost_usd: number | null
  latency_ms: number
  error: string | null
}

export interface TriageResult {
  id: number
  group_id: number
  state: TriageState
  method: 'rule' | 'workflow' | 'agent' | null
  model: string | null
  prompt_version: string | null
  cause: Cause | null
  summary: string | null
  next_step: string | null
  evidence: Quote[]
  notes: string[]
  error: string | null
}

export interface DocSource {
  number: number
  id: number
  page: string
  heading: string
  url: string
  content: string
}

export interface Stats {
  explained: number
  broken: number
  asked_person: number
  checked: number
  agreed: number
  by_rule: number
  p50_seconds: number | null
  p95_seconds: number | null
  input_tokens: number
  output_tokens: number
  cost_usd: number | null
  used_today: number
  daily_limit: number
  unstable_tests: { test_key: string; title: string; runs: number; flaky: number; failed: number }[]
}

export interface TriageScore {
  split: 'dev' | 'test'
  method: string
  label: string
  model: string | null
  faults: number
  correct: number
  correct_interval: [number, number]
  wrong: number
  asked: number
  wrong_without_checks: number
  quotes: number
  quotes_found: number | null
  median_seconds: number | null
  mean_input_tokens: number | null
  mean_output_tokens: number | null
}

export interface SearchScore {
  name: string
  questions: number
  median_ms: number
  all: { recall_1: number; recall_3: number; recall_5: number; mrr_10: number }
}

export interface AskScore {
  model: string
  answerable: number
  answered: number
  with_citation: number
  cites_right_section: number
  invalid_citations: number
  from_elsewhere: number
  refused: number
}

export interface EvaluationReport {
  measured_on: string
  model_notes: string[]
  triage: TriageScore[]
  retrieval: { modes: SearchScore[]; chunk_sizes: SearchScore[] } | null
  ask: AskScore | null
  injection: { model: string; cases: number; obeyed: number } | null
}
