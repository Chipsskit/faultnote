import { useState, type FormEvent } from 'react'
import { Api } from '../lib/api'
import './ConnectPage.css'

interface Props {
  demoKey: string | null
  onConnect: (key: string) => void
}

export function ConnectPage({ demoKey, onConnect }: Props) {
  const [key, setKey] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const [checking, setChecking] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setChecking(true)
    setProblem(null)
    try {
      await new Api(key.trim()).stats()
      onConnect(key.trim())
    } catch (error) {
      setProblem(error instanceof Error ? error.message : 'The key could not be checked.')
      setChecking(false)
    }
  }

  return (
    <main className="connect">
      <p className="wordmark">
        <mark>FaultNote</mark>
      </p>
      <h1>A red test run says that something broke. FaultNote says what.</h1>
      <p>
        It reads the page, the network calls, the commit and the history of each failed Playwright test, names
        one cause, and shows the words it is based on. When the evidence is thin, it asks you.
      </p>
      {demoKey && (
        <div className="demo">
          <button type="button" onClick={() => onConnect(demoKey)}>
            Open the demo
          </button>
          <p className="muted">Two small apps, broken on purpose. No account needed.</p>
        </div>
      )}
      <form onSubmit={(event) => void submit(event)}>
        <label htmlFor="key">Or use the API key of your project</label>
        <div className="key-row">
          <input
            id="key"
            type="password"
            autoComplete="off"
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          <button type="submit" className="quiet" disabled={!key.trim() || checking}>
            {checking ? 'Checking…' : 'Open project'}
          </button>
        </div>
        {problem && (
          <p role="alert" className="problem">
            {problem}
          </p>
        )}
      </form>
    </main>
  )
}
