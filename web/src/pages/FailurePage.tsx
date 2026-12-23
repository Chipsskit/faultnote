import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { CauseTag } from '../components/CauseTag'
import { ConfirmCause } from '../components/ConfirmCause'
import { EvidenceList } from '../components/EvidenceList'
import { ResultStrip } from '../components/ResultStrip'
import { Loading, Problem } from '../components/Status'
import { TriageSteps } from '../components/TriageSteps'
import { CAUSES, EVIDENCE, isEvidenceId } from '../lib/causes'
import { formatDate, headline, plural } from '../lib/format'
import type { GroupDetail, TriageResult } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useTriage } from '../lib/useTriage'
import './FailurePage.css'

export function FailurePage() {
  const id = Number(useParams().groupId)
  const api = useApi()
  const query = useQuery({ queryKey: ['group', id], queryFn: () => api.group(id) })

  if (query.isPending) return <Loading what="the failure" />
  if (query.error) return <Problem error={query.error} retry={() => void query.refetch()} />
  // The key gives every failure its own state. Without it, a half-written note would move along.
  return <Failure key={id} group={query.data} />
}

function Failure({ group }: { group: GroupDetail }) {
  const triage = useTriage(group.id, group.triage_id)
  const { result, working } = triage
  const first = group.tests[0]
  const done = !working && result?.state === 'done'

  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/runs">Test runs</Link> <span aria-hidden="true">/</span>{' '}
        <Link to={`/runs/${group.run_id}`}>{headline(group.commit_message)}</Link>
      </nav>
      <header className="failure-head">
        <h1>{first?.title}</h1>
        {group.tests.length > 1 && (
          <details>
            <summary>and {plural(group.tests.length - 1, 'more test')} with the same error</summary>
            <ul>
              {group.tests.slice(1).map((test) => (
                <li key={test.title}>{test.title}</li>
              ))}
            </ul>
          </details>
        )}
        <p className="failure-history">
          <ResultStrip
            results={[...group.history.map((item) => item.status), first?.status ?? 'failed']}
            label={`Results of this test, oldest first: ${[...group.history.map((item) => item.status), first?.status].join(', ')}`}
          />
          <span className="muted">
            {group.history.length
              ? `The last ${group.history.length} runs and this one`
              : 'First run of this test'}
            , {formatDate(group.started_at)}
          </span>
        </p>
      </header>

      <div className="failure">
        <div className="answer">
          <section aria-labelledby="answer-title" aria-live="polite" aria-busy={working}>
            {done && result ? (
              <Answer result={result} />
            ) : (
              <>
                <h2 id="answer-title">{working ? 'Looking for the cause…' : 'Why did it fail?'}</h2>
                {!working && result?.state === 'failed' && (
                  <p role="alert" className="problem">
                    No answer this time. {result.error}
                  </p>
                )}
                {working && triage.steps.length > 0 && <TriageSteps steps={triage.steps} />}
              </>
            )}
            {triage.problem && (
              <p role="alert" className="problem">
                {triage.problem}
              </p>
            )}
            {!working && (
              <button type="button" className={result ? 'quiet' : ''} onClick={triage.start}>
                {result ? 'Explain again' : 'Explain this failure'}
              </button>
            )}
          </section>

          {!working && (
            <ConfirmCause
              groupId={group.id}
              suggested={result?.cause ?? null}
              confirmed={group.confirmed_cause}
              note={group.confirmed_note}
            />
          )}

          {done && triage.steps.length > 0 && (
            <details className="trace">
              <summary>How it got there</summary>
              <TriageSteps steps={triage.steps} />
            </details>
          )}
        </div>

        <EvidenceList evidence={group.evidence} quotes={done ? result.evidence : []} />
      </div>
    </>
  )
}

function Answer({ result }: { result: TriageResult }) {
  const cause = result.cause ?? 'needs_human'
  return (
    <>
      <h2 id="answer-title" className="verdict">
        <CauseTag cause={cause} />
      </h2>
      <p className="meaning">{CAUSES[cause].meaning}.</p>
      <p>{result.summary}</p>
      {result.evidence.length > 0 && (
        <ul className="quotes" aria-label="Evidence">
          {result.evidence.map((quote, index) => (
            <li key={`${quote.source}-${quote.quote}`}>
              <q>{quote.quote}</q>
              {isEvidenceId(quote.source) ? (
                <a href={`#quote-${index + 1}`}>Show in {EVIDENCE[quote.source].toLowerCase()}</a>
              ) : (
                <span className="muted">Playwright docs</span>
              )}
            </li>
          ))}
        </ul>
      )}
      <h3>Next step</h3>
      <p>{result.next_step}</p>
      <p className="muted made-by">
        {result.method === 'rule'
          ? 'Answered by a written rule, without a model.'
          : `Answered by ${result.model}.`}{' '}
        {result.notes.length > 0 && `Our checks changed ${plural(result.notes.length, 'thing')}, see below.`}
      </p>
    </>
  )
}
