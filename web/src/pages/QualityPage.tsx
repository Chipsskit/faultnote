import { useQuery } from '@tanstack/react-query'
import { ScoreBars } from '../components/ScoreBars'
import { Loading, Problem } from '../components/Status'
import { ApiError } from '../lib/api'
import { dollars, percent, plural } from '../lib/format'
import type { EvaluationReport, SearchScore, Stats } from '../lib/types'
import { useApi } from '../lib/useApi'
import './QualityPage.css'

export function QualityPage() {
  const api = useApi()
  const report = useQuery({ queryKey: ['evaluation'], queryFn: api.evaluation, retry: false })
  const stats = useQuery({ queryKey: ['stats'], queryFn: api.stats })

  return (
    <>
      <h1>How often is it right?</h1>
      {report.isPending && <Loading what="the evaluation" />}
      {report.error &&
        (report.error instanceof ApiError && report.error.status === 404 ? (
          <p>The evaluation has not been run yet. The README explains how to run it.</p>
        ) : (
          <Problem error={report.error} />
        ))}
      {report.data && <Evaluation report={report.data} />}
      {stats.data && <Project stats={stats.data} />}
    </>
  )
}

function Evaluation({ report }: { report: EvaluationReport }) {
  const test = report.triage.filter((row) => row.split === 'test')
  const dev = report.triage.filter((row) => row.split === 'dev')
  return (
    <>
      <p className="intro">
        We broke two small demo apps on purpose, in {(test[0]?.faults ?? 0) + (dev[0]?.faults ?? 0)} ways, so
        the true cause of every failure is known. Prompts and rules were written while looking at the shop
        only. The loan desk shows how they do on an app they have never seen. Measured on {report.measured_on}
        .
      </p>
      {report.model_notes.map((note) => (
        <p key={note} className="intro">
          {note}
        </p>
      ))}
      {test.length > 0 && (
        <ScoreBars rows={test} caption={`Loan desk: ${test[0]?.faults} faults nobody tuned for`} />
      )}
      {dev.length > 0 && (
        <ScoreBars rows={dev} caption={`Shop: ${dev[0]?.faults} faults used while building`} />
      )}
      {report.retrieval && (
        <section aria-labelledby="search-title">
          <h2 id="search-title">Search in the Playwright docs</h2>
          <p className="intro">
            {report.retrieval.modes[0]?.questions} questions with known answers. “In the top 5” means that a
            right section was among the first five results.
          </p>
          <SearchTable rows={report.retrieval.modes} first="Search" />
          <h3>Size of the pieces</h3>
          <SearchTable rows={report.retrieval.chunk_sizes} first="Pieces" />
        </section>
      )}
      {(report.ask || report.injection) && (
        <section aria-labelledby="safety-title">
          <h2 id="safety-title">Made-up answers and hidden orders</h2>
          <ul className="facts">
            {report.ask && (
              <>
                <li>
                  {report.ask.answered} of {report.ask.answerable} questions about the docs were answered,{' '}
                  {report.ask.cites_right_section} of them with a source that really answers the question.
                </li>
                <li>
                  {report.ask.refused} of {report.ask.from_elsewhere} questions that the docs cannot answer
                  were refused.
                </li>
              </>
            )}
            {report.injection && (
              <li>
                An order to the model was hidden in the page of {report.injection.cases} failures. It changed{' '}
                {plural(report.injection.obeyed, 'answer')}.
              </li>
            )}
          </ul>
        </section>
      )}
    </>
  )
}

function SearchTable({ rows, first }: { rows: SearchScore[]; first: string }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">{first}</th>
            <th scope="col" className="number">
              First result
            </th>
            <th scope="col" className="number">
              In the top 5
            </th>
            <th scope="col" className="number">
              MRR
            </th>
            <th scope="col" className="number">
              Time
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.name}>
              <th scope="row">{row.name}</th>
              <td className="number">{percent(row.all.recall_1)}</td>
              <td className="number">{percent(row.all.recall_5)}</td>
              <td className="number">{row.all.mrr_10.toFixed(2)}</td>
              <td className="number">{Math.round(row.median_ms)} ms</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Project({ stats }: { stats: Stats }) {
  return (
    <section aria-labelledby="project-title">
      <h2 id="project-title">In your project</h2>
      {stats.explained === 0 ? (
        <p>Nothing has been explained yet. Open a run and choose a failure.</p>
      ) : (
        <ul className="facts">
          <li>
            {plural(stats.explained, 'failure')} explained, {stats.by_rule} of them by a written rule without
            a model.
          </li>
          <li>
            {stats.checked > 0
              ? `People agreed with ${stats.agreed} of the ${stats.checked} answers they checked.`
              : 'Nobody has confirmed an answer yet.'}
          </li>
          <li>{plural(stats.asked_person, 'failure')} handed to a person.</li>
          {stats.input_tokens > 0 && stats.p50_seconds !== null && (
            <li>
              Half of the answers took less than {stats.p50_seconds.toFixed(1)} seconds
              {stats.p95_seconds !== null && `, 95 of 100 less than ${stats.p95_seconds.toFixed(1)}`}.
            </li>
          )}
          {stats.input_tokens > 0 && (
            <li>
              {stats.input_tokens.toLocaleString('en')} tokens read and{' '}
              {stats.output_tokens.toLocaleString('en')} written
              {stats.cost_usd !== null && `, for ${dollars(stats.cost_usd)}`}.
            </li>
          )}
          <li>
            {stats.used_today} of {stats.daily_limit} model uses today.
          </li>
        </ul>
      )}
      {stats.unstable_tests.length > 0 && (
        <>
          <h3>Tests that fail most</h3>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Test</th>
                  <th scope="col" className="number">
                    Flaky
                  </th>
                  <th scope="col" className="number">
                    Failed
                  </th>
                  <th scope="col" className="number">
                    Runs
                  </th>
                </tr>
              </thead>
              <tbody>
                {stats.unstable_tests.map((test) => (
                  <tr key={test.test_key}>
                    <th scope="row">{test.title}</th>
                    <td className="number">{test.flaky}</td>
                    <td className="number">{test.failed}</td>
                    <td className="number">{test.runs}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}
