import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { ChangeEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ResultStrip } from '../components/ResultStrip'
import { Empty, Loading, Problem } from '../components/Status'
import { formatDate, headline, plural } from '../lib/format'
import type { RunSummary, TestStatus } from '../lib/types'
import { useApi } from '../lib/useApi'
import './RunsPage.css'

export function RunsPage() {
  const api = useApi()
  const runs = useQuery({ queryKey: ['runs'], queryFn: api.runs })

  return (
    <>
      <header className="page-head">
        <h1>Test runs</h1>
        <UploadRun />
      </header>
      {runs.isPending && <Loading what="the runs" />}
      {runs.error && <Problem error={runs.error} retry={() => void runs.refetch()} />}
      {runs.data?.length === 0 && (
        <Empty title="No runs yet">
          <p>
            Add the FaultNote reporter to your Playwright config, or upload a run file with the button above.
          </p>
        </Empty>
      )}
      {runs.data && runs.data.length > 0 && (
        <ul className="runs">
          {runs.data.map((run) => (
            <RunRow key={run.id} run={run} />
          ))}
        </ul>
      )}
    </>
  )
}

function RunRow({ run }: { run: RunSummary }) {
  const open = run.groups - run.confirmed
  const strip: TestStatus[] = [
    ...Array<TestStatus>(run.failed).fill('failed'),
    ...Array<TestStatus>(run.flaky).fill('flaky'),
    ...Array<TestStatus>(run.passed).fill('passed'),
  ]
  return (
    <li>
      <Link to={`/runs/${run.id}`} className="run">
        <ResultStrip
          results={strip}
          label={`${run.failed} failed, ${run.flaky} flaky, ${run.passed} passed`}
        />
        <span className="run-name">{headline(run.commit_message)}</span>
        <span className="run-open">
          {run.groups === 0 ? 'All passed' : open ? `${plural(open, 'failure')} to check` : 'All checked'}
        </span>
        <time dateTime={run.started_at}>{formatDate(run.started_at)}</time>
      </Link>
    </li>
  )
}

function UploadRun() {
  const api = useApi()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const upload = useMutation({
    mutationFn: async (file: File) => api.upload(await file.text()),
    onSuccess: async ({ run_id }) => {
      await queries.invalidateQueries({ queryKey: ['runs'] })
      await navigate(`/runs/${run_id}`)
    },
  })

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (file) upload.mutate(file)
    event.target.value = '' // choosing the same file again should work
  }

  return (
    <div className="upload">
      <label className="button">
        {upload.isPending ? 'Uploading…' : 'Upload a run'}
        <input type="file" accept="application/json,.json" onChange={choose} disabled={upload.isPending} />
      </label>
      {upload.error && (
        <p role="alert" className="problem">
          {upload.error.message}
        </p>
      )}
    </div>
  )
}
