/** The upload format. `backend/src/faultnote/models.py` checks the same shape on arrival. */

export interface PageRequest {
  method: string
  url: string
  /** `null` while no answer had arrived when the test gave up. */
  status: number | null
  duration_ms: number
  error?: string
  /** The start of the answer, kept only for answers of 400 and above. */
  body?: string
}

export interface PageActivity {
  console: string[]
  requests: PageRequest[]
}

export interface FailureUpload extends PageActivity {
  message: string
  snippet: string
  page_snapshot: string
}

export type TestStatus = 'passed' | 'failed' | 'flaky' | 'skipped'

export interface TestUpload {
  key: string
  file: string
  title: string
  status: TestStatus
  duration_ms: number
  retries: number
  failure: FailureUpload | null
}

export interface RunUpload {
  run: {
    ci_run_id: string
    branch: string
    commit_sha: string
    commit_message: string
    changed_files: string[]
    started_at: string
  }
  tests: TestUpload[]
}

export const ACTIVITY_ATTACHMENT = 'faultnote-activity'
