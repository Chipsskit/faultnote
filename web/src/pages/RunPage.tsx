import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { CauseTag } from '../components/CauseTag'
import { ResultStrip } from '../components/ResultStrip'
import { Loading, Problem } from '../components/Status'
import { formatDate, headline, plural } from '../lib/format'
import type { GroupSummary } from '../lib/types'
import { useApi } from '../lib/useApi'
import './RunPage.css'

export function RunPage() {
  const id = Number(useParams().runId)
  const api = useApi()
  const query = useQuery({ queryKey: ['run', id], queryFn: () => api.run(id) })

  if (query.isPending) return <Loading what="the run" />
  if (query.error) return <Problem error={query.error} retry={() => void query.refetch()} />

  const run = query.data
  const failing = run.tests.filter((test) => test.status === 'failed' || test.status === 'flaky').length
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/runs">Test runs</Link>
      </nav>
      <header className="page-head">
        <div>
          <h1>{headline(run.commit_message)}</h1>
          <p className="muted">
            {formatDate(run.started_at)} on {run.branch}, commit <code>{run.commit_sha.slice(0, 8)}</code>
          </p>
        </div>
        <ResultStrip
          results={run.tests.map((test) => test.status)}
          label={`${failing} of ${run.tests.length} tests did not pass`}
        />
      </header>
      {run.groups.length === 0 ? (
        <p>Every test passed. There is nothing to explain.</p>
      ) : (
        <>
          <p>
            {plural(failing, 'test')} did not pass, with {plural(run.groups.length, 'different error')}.
          </p>
          <ul className="groups">
            {run.groups.map((group) => (
              <li key={group.id}>
                <Link to={`/failures/${group.id}`} className="group">
                  <span className="group-title">{group.title}</span>
                  <span className="group-count">{plural(group.failures, 'test')}</span>
                  <span className="group-cause">
                    <GroupCause group={group} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}

function GroupCause({ group }: { group: GroupSummary }) {
  if (group.confirmed_cause)
    return (
      <>
        <CauseTag cause={group.confirmed_cause} /> <small>confirmed</small>
      </>
    )
  if (group.triage_state === 'queued' || group.triage_state === 'running') return <span>Working on it…</span>
  if (group.triage_cause)
    return (
      <>
        <CauseTag cause={group.triage_cause} /> <small>suggested</small>
      </>
    )
  return <span className="muted">Not explained yet</span>
}
