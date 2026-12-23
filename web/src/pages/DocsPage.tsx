import { useState, type FormEvent } from 'react'
import { readEvents } from '../lib/sse'
import type { DocSource } from '../lib/types'
import { useApi } from '../lib/useApi'
import './DocsPage.css'

const EXAMPLES = [
  'How do I wait for a slow request?',
  'What does "subtree intercepts pointer events" mean?',
  'How do I log in once for all tests?',
]

interface Answer {
  sources: DocSource[]
  text: string
  invalid: number[]
  state: 'searching' | 'writing' | 'done'
  problem: string | null
}

const START: Answer = { sources: [], text: '', invalid: [], state: 'searching', problem: null }

export function DocsPage() {
  const api = useApi()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)
  const busy = answer !== null && answer.state !== 'done'

  async function ask(text: string) {
    const change = (next: Partial<Answer> | ((now: Answer) => Partial<Answer>)) =>
      setAnswer((now) => now && { ...now, ...(typeof next === 'function' ? next(now) : next) })
    setQuestion(text)
    setAnswer(START)
    try {
      const body = JSON.stringify({ question: text })
      for await (const { name, data } of readEvents('/v1/docs/ask', {
        method: 'POST',
        headers: api.headers(),
        body,
      })) {
        if (name === 'sources') change({ sources: data as DocSource[], state: 'writing' })
        if (name === 'text') change((now) => ({ text: now.text + String(data) }))
        if (name === 'done') change({ invalid: (data as { invalid_citations: number[] }).invalid_citations })
        if (name === 'problem') change({ problem: String(data) })
      }
    } catch (error) {
      change({ problem: error instanceof Error ? error.message : 'Something went wrong.' })
    }
    change({ state: 'done' })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (question.trim().length >= 3) void ask(question.trim())
  }

  return (
    <>
      <h1>Ask the Playwright docs</h1>
      <p className="lead">Answers come only from the official documentation, with a link to every source.</p>
      <form className="ask" onSubmit={submit}>
        <label htmlFor="question">Your question</label>
        <input
          id="question"
          value={question}
          maxLength={500}
          autoComplete="off"
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button type="submit" disabled={busy || question.trim().length < 3}>
          Ask
        </button>
      </form>
      {!answer && (
        <ul className="examples" aria-label="Example questions">
          {EXAMPLES.map((example) => (
            <li key={example}>
              <button type="button" className="quiet" onClick={() => void ask(example)}>
                {example}
              </button>
            </li>
          ))}
        </ul>
      )}
      {answer && (
        <div className="reply" aria-live="polite" aria-busy={busy}>
          {answer.state === 'searching' && <p role="status">Searching the docs…</p>}
          {answer.text && <CitedText text={answer.text} sources={answer.sources} />}
          {answer.state === 'writing' && !answer.text && (
            <p role="status">Reading {answer.sources.length} sections…</p>
          )}
          {answer.problem && (
            <p role="alert" className="problem">
              {answer.problem}
            </p>
          )}
          {answer.state === 'done' && !answer.text && !answer.problem && (
            <p>No model is set up, so there is no written answer. These sections fit your question best.</p>
          )}
          {answer.invalid.length > 0 && (
            <p className="problem">
              The answer points to a source that does not exist ({answer.invalid.join(', ')}). Check it before
              you use it.
            </p>
          )}
          {answer.sources.length > 0 && (
            <>
              <h2>Sources</h2>
              <ol className="sources">
                {answer.sources.map((source) => (
                  <li key={source.id} id={`source-${source.number}`}>
                    <a href={source.url} target="_blank" rel="noreferrer">
                      {source.content.split('\n', 1)[0]}
                    </a>
                    <p>{preview(source.content)}</p>
                  </li>
                ))}
              </ol>
            </>
          )}
        </div>
      )}
    </>
  )
}

/** Turns [1] into a link to the first source. The rest stays plain text, so nothing in it can run. */
function CitedText({ text, sources }: { text: string; sources: DocSource[] }) {
  return (
    <p className="reply-text">
      {text.split(/(\[\d{1,2}\])/).map((part, index) => {
        const number = Number(/^\[(\d{1,2})\]$/.exec(part)?.[1])
        return sources.some((source) => source.number === number) ? (
          // oxlint-disable-next-line react/no-array-index-key
          <a key={index} href={`#source-${number}`} aria-label={`Source ${number}`}>
            {part}
          </a>
        ) : (
          part
        )
      })}
    </p>
  )
}

function preview(content: string): string {
  const text = content.split('\n').slice(2).join(' ').replaceAll(/[`*]+/g, '')
  return `${text.slice(0, 180)}…`
}
