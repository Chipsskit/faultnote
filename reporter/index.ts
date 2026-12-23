import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, relative } from 'node:path'
import type { FullConfig, Reporter, Suite, TestCase, TestResult } from '@playwright/test/reporter'
import {
  ACTIVITY_ATTACHMENT,
  type FailureUpload,
  type PageActivity,
  type RunUpload,
  type TestStatus,
  type TestUpload,
} from './types'

export interface FaultNoteOptions {
  /** Where to send the run. Without it, the run is only written to `outputFile`. */
  url?: string
  apiKey?: string
  outputFile?: string
}

const STATUS: Record<ReturnType<TestCase['outcome']>, TestStatus> = {
  expected: 'passed',
  unexpected: 'failed',
  flaky: 'flaky',
  skipped: 'skipped',
}

/** Collects one Playwright run and hands it to FaultNote. */
export default class FaultNoteReporter implements Reporter {
  private rootDir = process.cwd()
  private startedAt = new Date()
  private suite: Suite | undefined

  constructor(private readonly options: FaultNoteOptions = {}) {}

  onBegin(config: FullConfig, suite: Suite): void {
    this.rootDir = config.rootDir
    this.suite = suite
    this.startedAt = new Date()
  }

  async onEnd(): Promise<void> {
    if (!this.suite) return
    const upload: RunUpload = {
      run: { ...describeCommit(), started_at: process.env.FAULTNOTE_STARTED_AT ?? this.startedAt.toISOString() },
      tests: this.suite.allTests().map((test) => this.describeTest(test)),
    }
    if (this.options.outputFile) {
      mkdirSync(dirname(this.options.outputFile), { recursive: true })
      writeFileSync(this.options.outputFile, JSON.stringify(upload, null, 2))
    }
    if (this.options.url && this.options.apiKey) await this.send(upload)
  }

  /** A reporting problem must never turn a green build red, so every error ends here. */
  private async send(upload: RunUpload): Promise<void> {
    try {
      const response = await fetch(new URL('/v1/runs', this.options.url), {
        method: 'POST',
        headers: { 'content-type': 'application/json', 'x-api-key': this.options.apiKey ?? '' },
        body: JSON.stringify(upload),
        signal: AbortSignal.timeout(15_000),
      })
      console.log(response.ok ? 'FaultNote: run uploaded' : `FaultNote: upload refused (${response.status})`)
    } catch (error) {
      console.log(`FaultNote: upload failed (${error instanceof Error ? error.message : String(error)})`)
    }
  }

  private describeTest(test: TestCase): TestUpload {
    const file = relative(this.rootDir, test.location.file)
    const failed = test.results.find((result) => result.error)
    return {
      key: `${file} > ${test.titlePath().slice(3).join(' > ')}`,
      file,
      title: test.title,
      status: STATUS[test.outcome()],
      duration_ms: Math.round(test.results.reduce((sum, result) => sum + result.duration, 0)),
      retries: Math.max(0, test.results.length - 1),
      failure: failed && test.outcome() !== 'skipped' ? describeFailure(failed) : null,
    }
  }
}

function describeFailure(result: TestResult): FailureUpload {
  const activity = readJson<PageActivity>(attachmentText(result, ACTIVITY_ATTACHMENT))
  return {
    message: plain(result.error?.message ?? 'Unknown error'),
    snippet: plain(result.error?.snippet ?? ''),
    page_snapshot: pageSnapshot(attachmentText(result, 'error-context')),
    console: activity?.console ?? [],
    requests: activity?.requests ?? [],
  }
}

/**
 * Playwright's `error-context` file mixes the page with instructions written for AI tools.
 * Only the page itself is evidence, so everything around it is dropped. The page is the first
 * `yaml` block. It has a "Page snapshot" title after a failed action and none after a failed `expect`.
 */
export function pageSnapshot(errorContext: string): string {
  return /^```yaml\n([\s\S]*?)\n```/m.exec(errorContext)?.[1] ?? ''
}

function attachmentText(result: TestResult, name: string): string {
  const attachment = result.attachments.find((item) => item.name === name)
  if (attachment?.body) return attachment.body.toString('utf8')
  if (attachment?.path) return readFileSync(attachment.path, 'utf8')
  return ''
}

function readJson<T>(text: string): T | null {
  try {
    return JSON.parse(text) as T
  } catch {
    return null
  }
}

/** Removes the terminal colours Playwright puts into its messages. */
export function plain(text: string): string {
  // eslint-disable-next-line no-control-regex
  return text.replace(/\u001b\[[0-9;]*m/g, '')
}

/** CI variables first, then git, then nothing. */
function describeCommit(): Omit<RunUpload['run'], 'started_at'> {
  const env = process.env
  return {
    ci_run_id: env.FAULTNOTE_RUN_ID ?? env.GITHUB_RUN_ID ?? randomUUID(),
    branch: env.FAULTNOTE_BRANCH ?? env.GITHUB_REF_NAME ?? git('rev-parse', '--abbrev-ref', 'HEAD'),
    commit_sha: env.FAULTNOTE_COMMIT_SHA ?? env.GITHUB_SHA ?? git('rev-parse', 'HEAD'),
    commit_message: env.FAULTNOTE_COMMIT_MESSAGE ?? git('log', '-1', '--format=%B'),
    changed_files: (env.FAULTNOTE_CHANGED_FILES ?? git('diff', '--name-only', 'HEAD~1'))
      .split('\n')
      .filter(Boolean),
  }
}

function git(...args: string[]): string {
  try {
    return execFileSync('git', args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim()
  } catch {
    return ''
  }
}
